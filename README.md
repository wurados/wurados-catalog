# Каталог WuradOS Store

Публичный `catalog.json` в ветке `main` читается магазином. При первом запуске каталог пуст. Внесите выпуски после публикации APK в GitHub Releases.

- `schema` определяет версию формата, сейчас `1`. Каждый объект `apps` содержит `id`, `packageName`, `name`, `description`, `icon`, `repository`, `certificateSha256` и массив `releases`.
- Выпуск содержит `version`, `versionCode`, `apkUrl`, `size` в байтах, `sha256`, `changes`, `publishedAt` в UTC и `channel` со значением `stable` или `experimental`.
- У каждого пакета собственный ID и сертификат. Коды версии растут сквозным порядком для обоих каналов. Ссылки ведут напрямую на APK в Releases соответствующего репозитория.

Для проверки запустите `python tools/catalog.py validate` с Python 3.10 или новее. Используйте `python tools/catalog.py add --help` для добавления релиза. Команда сверяет размер и хеш скачанного APK с метаданными, а для уже зарегистрированного приложения проверяет идентичность пакета и сертификата. GitHub Actions запускает валидатор при push и pull request.
