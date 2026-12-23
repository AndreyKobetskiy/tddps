# Источники и условия использования

`static/pump.glb` является производной от двух CAD-файлов FDA, опубликованных
в комплекте **Computational Benchmark #2**. Исходные STEP-поверхности
триангулированы в OCCT, координаты равномерно масштабированы для
просмотра, а корпус и ротор записаны как отдельные узлы glTF.
[Папка эталона и оригинальный архив](https://github.com/OSEL-DAM/CFD-and-Blood-Damage-Benchmarks/tree/main/Blood%20Pump).

Уведомление FDA об общественном достоянии и переработках находится в
[описании исходного репозитория](https://github.com/OSEL-DAM/CFD-and-Blood-Damage-Benchmarks#disclaimer).

`static/vendor` содержит файлы Three.js 0.180.0 под лицензией MIT.
Исходный текст лицензии сохранён в [static/vendor/LICENSE](static/vendor/LICENSE).
[Релиз Three.js r180](https://github.com/mrdoob/three.js/releases/tag/r180).

Для воспроизведения конвертации извлеките `pump_housing.stp` и
`pump_rotor.stp` из вложенного `Pump_CAD_files/CAD_files.zip`.
В проект включён готовый GLB, Node.js и OCCT нужны только для повторной
конвертации.

```powershell
npm install --no-save occt-import-js@0.0.23
node tools/convert-cad.cjs node_modules/occt-import-js/dist/occt-import-js.js <каталог-STEP> static/pump.glb
```
