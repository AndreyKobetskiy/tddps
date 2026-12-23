"""Equipment-level rules for 10 Hz measurements, one state per machine."""
from collections import defaultdict, deque
from statistics import median

from src.simulation.telemetry_modes import LEVELS, MODES

RULES = ("range_detector", "rate_of_change", "model_residual", "cusum")


class ProcessRules:
    def __init__(self):
        self.level = None
        self.changed = None
        self.stopped_samples = 0
        self.restart = False
        self.restarted_at = None
        self.history = defaultdict(lambda: deque(maxlen=31))
        self.sums = defaultdict(lambda: (0., 0.))
        self.recovering = set()
        self.in_band = defaultdict(int)
        self.streak = defaultdict(int)

    def predict(self, spec, timestamp, readings):
        mode, modes, drive = MODES[spec.kind]
        # Coolant still circulates while the refrigeration unit is stopped.
        if spec.kind == "chiller":
            drive = "fan_speed_rpm"
        drive_noise = spec.noise[spec.fields.index(drive)]
        stopped = abs(median(readings[drive].values())) <= 4 * drive_noise
        reports = list(readings[mode].values())
        # Keep the last agreed regime if the two observers disagree.
        if len(set(reports)) == 1:
            level = LEVELS[modes.index(reports[0])]
            if level != self.level:
                self.previous = self.level if self.level is not None else level
                self.level = level
                self.changed = timestamp
                self.restart = self.stopped_samples >= 5
        if self.stopped_samples >= 5 and not stopped:
            self.restarted_at = timestamp
        self.stopped_samples = self.stopped_samples + 1 if stopped else 0
        if self.level is None:
            return
        age = (timestamp - self.changed) / 1000
        starting = self.restarted_at is not None and timestamp - self.restarted_at < 15000
        for field, base, gain, noise in zip(spec.fields, spec.base, spec.response, spec.noise):
            if field == "current_a":
                base, gain = 2.5, 12.0  # nominal load = 100 * level
            value = median(readings[field].values())
            thermal = "_temp_" in field
            level = self.level
            if thermal and age < 12:
                level = self.previous + (level - self.previous) * age / 12
                if self.restart and gain:
                    # On a measured restart the thermal response may lead the
                    # nominal ramp. Keep both outer limits of the envelope.
                    low, high = sorted((level, self.level))
                    level = min(high, max(low, (value - base) / gain))
            # Model permits the two 3% oscillations in the nominal generator.
            residual = value - (base + gain * level)
            span = abs(gain)
            tolerance = .06 * span + 4 * noise
            center = base + gain * (LEVELS[0] + LEVELS[-1]) / 2
            radius = span * (LEVELS[-1] - LEVELS[0]) / 2 + tolerance

            # Compare the last 0.5 s with the same window 2.6 s earlier.
            history = self.history[field]
            history.append((value, residual))
            rate_score = 0.
            if len(history) == 31 and age >= 3:
                samples = list(history)
                change = median(v for v, _ in samples[-5:]) - median(v for v, _ in samples[:5])
                # A steep return towards the nominal trajectory is not a new
                # excursion. Compare signed model errors at both ends.
                old_error = median(e for _, e in samples[:5])
                new_error = median(e for _, e in samples[-5:])
                limit = .032 * span + 4 * noise
                if thermal and age < 15:
                    limit += span * abs(self.level - self.previous) * 2.6 / 12
                returning = abs(new_error) < abs(old_error) and abs(new_error) <= tolerance
                if abs(residual) <= tolerance and abs(old_error) > tolerance:
                    returning = True
                # During restart a rapid ramp within the operating envelope
                # is expected until the thermal transition leaves both windows.
                startup_ramp = starting and abs(residual) <= tolerance
                if not returning and not startup_ramp:
                    rate_score = abs(change) / limit

            # Two-sided CUSUM with clipped innovations to limit sensor spikes.
            innovation = max(-3., min(3., residual / (.06 * span + 2 * noise)))
            pos, neg = self.sums[field]
            pos = max(0., pos + innovation - 1)
            neg = max(0., neg - innovation - 1)
            # Bound accumulated evidence without silencing a continuing fault.
            pos, neg = min(pos, 24.), min(neg, 24.)
            if max(pos, neg) > 12 or self.streak[field, "model_residual"] >= 5:
                self.recovering.add(field)
            if field in self.recovering:
                # Use the inner band for release. Only this channel is reset.
                inside = abs(residual) <= .06 * span + 3 * noise
                self.in_band[field] = self.in_band[field] + 1 if inside else 0
                if self.in_band[field] >= 5:
                    self.recovering.remove(field)
                    self.in_band[field] = 0
                    pos = neg = rate_score = 0.
                    # Do not compare recovered values to the old ramp.
                    history.clear()
                    history.append((value, residual))
            self.sums[field] = pos, neg
            # Keep accumulated evidence until confirmed recovery, but do not
            # report a historical excursion as a current in-band reading.
            cusum = (pos if innovation > 1 else neg if innovation < -1 else 0.) / 12
            scores = (abs(value - center) / radius, rate_score,
                      abs(residual) / tolerance, cusum)
            for method, score in zip(RULES, scores):
                key = field, method
                self.streak[key] = self.streak[key] + 1 if score > 1 else 0
                if self.streak[key] >= (1 if method == "cusum" else 5):
                    event = dict(observer=None, method=method, score=score, value=value)
                    if method == "model_residual":
                        event["expected"] = base + gain * level
                    yield field, event
