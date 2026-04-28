# Video Uniquizer

Локальный CLI-инструмент для пакетной генерации заметно отличающихся версий коротких видео через FFmpeg.

Скрипт берет ролики из `input/`, делает усиленные визуальные и аудио изменения, очищает исходные метаданные и кладет готовые `.mp4` прямо в `output/` без подпапок и без JSON.

## Что меняется

По умолчанию используется агрессивный пресет `strong`. Он рандомизирует:

- сильнее выраженный zoom и crop;
- поворот кадра;
- смещение crop по X/Y, чтобы центр кадра отличался;
- brightness, contrast, saturation, gamma;
- hue shift;
- noise;
- короткую почти прозрачную вспышку случайного текста;
- едва заметную темную рамку по краям;
- unsharp или мягкий blur;
- иногда horizontal flip;
- скорость видео;
- громкость, темп, тихий шум и плавные микроколебания громкости аудио;
- trim начала ролика;
- CRF качества;
- ограничение bitrate через `-maxrate/-bufsize`, чтобы файлы не раздувались из-за шумов.

Если результат кажется слишком сильным, можно вручную запустить `--preset medium` или `--preset light`.

## Структура

```text
video-uniquizer/
  input/
  output/
  presets.json
  uniquize.py
  run.bat
  README.md
```

Положите исходные видео в `input/`. Поддерживаются:

```text
.mp4 .mov .mkv .webm
```

## Установка FFmpeg на Windows

Через Winget:

```powershell
winget install Gyan.FFmpeg
```

Потом закройте и заново откройте терминал. Проверьте:

```powershell
ffmpeg -version
ffprobe -version
```

Если команды не находятся, добавьте папку `bin` из установки FFmpeg в `PATH`.

## Запуск

Самый простой вариант:

```text
run.bat
```

Или из терминала:

```powershell
python uniquize.py
```

При обычном запуске скрипт спросит только количество вариантов:

```text
How many variants per video? [3]:
```

## Примеры

Сделать 3 варианта на каждый ролик:

```powershell
python uniquize.py --count 3
```

Сделать 5 вариантов с самым сильным пресетом:

```powershell
python uniquize.py --count 5 --preset strong
```

Сделать менее агрессивные варианты:

```powershell
python uniquize.py --count 5 --preset medium
python uniquize.py --count 5 --preset light
```

Сделать vertical layout 1080x1920 с размытым фоном:

```powershell
python uniquize.py --count 3 --blur-bg
```

Только посмотреть FFmpeg-команды без обработки:

```powershell
python uniquize.py --count 2 --dry-run
```

Искать видео во вложенных папках:

```powershell
python uniquize.py --recursive --count 3
```

Перезаписывать `output/001.mp4`, `output/002.mp4` и так далее:

```powershell
python uniquize.py --overwrite --count 3
```

Зафиксировать качество:

```powershell
python uniquize.py --count 3 --crf 20
```

Ограничить размер через bitrate cap:

```powershell
python uniquize.py --count 3 --maxrate 12M
```

Добавить маленький служебный overlay:

```powershell
python uniquize.py --count 3 --overlay
python uniquize.py --count 3 --overlay --overlay-text batch01
```

## Где искать результат

Результаты складываются прямо в `output/`:

```text
output/001.mp4
output/002.mp4
output/003.mp4
```

Если файлы уже есть и `--overwrite` не указан, скрипт продолжит с ближайшего свободного номера.

## Метаданные

Скрипт не переносит метаданные исходника в результат:

- `-bitexact`
- `-map_metadata -1`
- `-map_chapters -1`
- очищаются типовые поля `title`, `artist`, `comment`, `description`, `creation_time`
- очищаются stream-поля `title`, `handler_name`, `vendor_id`

Технические поля, которые сам FFmpeg или MP4-контейнер добавляет при кодировании, могут оставаться. Исходные метаданные ролика при этом не копируются.

## presets.json

Диапазоны эффектов лежат в `presets.json`. Можно усилить или ослабить:

```json
"strong": {
  "zoom": [1.16, 1.34],
  "rotate": [-9.0, 9.0],
  "contrast": [0.9, 1.15],
  "saturation": [0.5, 1.75],
  "noise": [4, 8],
  "audio_noise": [0.00045, 0.0022],
  "edge_frame_probability": 0.8,
  "flash_text_opacity": [0.014, 0.04],
  "crf": [24, 28],
  "maxrate": "18M",
  "hflip_probability": 0.35
}
```

Если не нужен horizontal flip, поставьте:

```json
"hflip_probability": 0
```

Если `presets.json` отсутствует или сломан, скрипт использует встроенные значения.

## Важно

Нет гарантии, что соцсети будут считать такие ролики уникальными: их алгоритмы неизвестны. Этот инструмент делает реальные визуальные и аудио изменения, но для больших объемов лучше дополнительно менять intro/outro, captions, crop/layout, обложки и порядок сцен.
