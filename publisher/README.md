# Издатель JARVIS Windows

Ключ активации подписывает только лицензии, ключ обновлений подписывает только манифесты. Храните закрытые ключи отдельно от Git и делайте резервную копию.

## Выдача и перенос

Для собственной новой сборки создайте ключи командой:

```sh
python3 -m pip install cryptography
python3 publisher/keys.py --keys /private/path/jarvis-keys init
```

Для выдачи с уже существующими ключами:

```sh
python3 publisher/keys.py --keys /private/path/jarvis-keys issue JARVIS.jarvis-request JARVIS.jarvis-license
```

Бот принимает личные сообщения и выдаёт лицензии для разрешённых Telegram ID. Команды владельца `/grant ID`, `/revoke ID` и `/log`. Заявки на сброс HWID и решения по ним сохраняются в SQLite Telegram Serverless. `/log` выгружает последние 100 событий. Заявку нельзя подтвердить с чужого Telegram ID или из группы.

## Развёртывание на Telegram

1. В [@BotFather](https://t.me/BotFather) выберите `@activator_jarvis_bot`, включите **Serverless** и откройте **CLI Access**. Используйте токен формата `app…:…` только в скрытом локальном приглашении.
2. С Node.js и Python на компьютере запустите `python3 publisher/configure.py --key /private/path/jarvis-keys/activation.key`. Укажите числовой Telegram ID владельца. Скрипт соберёт JavaScript, отправит код и применит добавочные миграции.
3. Напишите боту `/start`, проверьте `/grant` и выдачу файла. Операторы проекта Telegram Serverless имеют доступ к развёрнутым серверным модулям, включая ключ активации. Держите доступ к проекту ограниченным.

## Выпуск обновления

Скачайте архив `jarvis-windows-x64` из успешной сборки Actions и подпишите извлечённый установщик:

```sh
python3 publisher/keys.py --keys /private/path/jarvis-keys manifest dist/JARVIS-Setup-0.5.0-x64.exe 0.5.0 release/update.json
```

Запишите номер запуска Actions в `release/build-run.txt`. Коммит этих двух файлов в `main` запускает публикацию только после проверки подписи и совпадения SHA-256 установщика. Для следующих выпусков обновите `VERSION` и используйте соответствующую версию в имени.
