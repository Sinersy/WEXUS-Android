# WEXUS Eclipse 1.1.0 — сборка и установка

Приложение использует HTTPS, авторизацию и SHA-256. Статическая проверка DEX, тесты JavaScript с имитацией API/Android-моста и Go-тесты шлюза на локальном стенде пройдены. Материалы мобильных испытаний представлены в screenshots/. Перед эксплуатацией настройте сервер и доверенный сертификат; храните резервную копию важных файлов.

## Резервное копирование при обновлении
Если исходное приложение всё ещё установлено, сначала сохраните его. `adb shell pm list packages | grep -i wexus` определяет имя пакета, `adb shell pm path app.wexus.mobile` показывает путь к APK. Скопируйте каждый указанный APK командой `adb pull <путь без package:>`. Для split APK нужны все части. Не удаляйте старую версию до сохранения данных. Новый APK подписан тестовым ключом, поэтому обновление поверх старого может быть невозможно.

## Сборка и тестирование

```sh
python3 -m pip install cryptography
python3 build.py
python3 check_dex.py WEXUS-Android.apk
node test_api.cjs
cd server
go test -v
go build -o wexus-security .
```

Сборщик генерирует ключ подписи при отсутствии локального ключа. Храните его отдельно, не публикуйте. Требуется Android 10+; target SDK 35. UI-тест использует Playwright и имитацию API/Android-моста (это не тест TLS и не тест Android). Из корня проекта:

```sh
python3 -m pip install playwright
python3 -m playwright install chromium
python3 test_mobile.py
```

Для установленного отдельно Chromium можно задать переменную `WEXUS_CHROMIUM_PATH` с путём к исполняемому файлу. Среда должна разрешать тестовую навигацию к `http://127.0.0.1:8765`.

## Настройка Radxa

Сначала сохраните конфигурацию текущего сервера и данные. Шлюз рассчитан на существующий REST API `/api/v1` (см. приложение Б отчёта). Определите фактический порт/адрес оригинального Go-сервера. Перенастройте его на loopback `127.0.0.1:8080` (или иной фактический loopback-порт). Убедитесь с помощью `ss -lntp`, что старый HTTP API не доступен через Wi-Fi. Не оставляйте открытый обход авторизации. Настройки backend должны соответствовать контракту API.

Создайте пароль устройства (не менее 12 байт), локальный УЦ и сертификат сервера в защищённом каталоге. УЦ и закрытые ключи не публиковать. Пример для Bash, OpenSSL и Go:

```sh
umask 077
read -rsp 'Device password: ' PW; echo
printf %s "$PW" | ./wexus-security hash-password > password.hash
unset PW
openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -keyout ca.key -out ca.crt -subj '/CN=WEXUS private CA' -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' -addext 'keyUsage=critical,keyCertSign,cRLSign'
openssl req -new -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj '/CN=192.168.50.1'
printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:192.168.50.1\n' > server.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 365 -out server.crt -extfile server.ext
openssl x509 -in ca.crt -noout -fingerprint -sha256
```

Проверьте отпечаток по независимому каналу и установите только `ca.crt` как пользовательский сертификат УЦ на Android. Закрытый ключ УЦ храните отдельно. Не отключайте проверку TLS. Сертификат сервера содержит IP SAN; при смене IP надо обновить сертификат и конфигурацию Android.

Запуск из каталога, где находятся `password.hash`, `server.crt`, `server.key`:

```sh
WEXUS_BACKEND=http://127.0.0.1:8080 WEXUS_LISTEN=192.168.50.1:443 ./wexus-security
```

Для порта 443 настройте ограниченную привилегию CAP_NET_BIND_SERVICE или соответствующую службу systemd с непривилегированным пользователем. Не открывайте старый API наружу. При необходимости задайте переменные WEXUS_PASSWORD_FILE, WEXUS_CERT, WEXUS_KEY с абсолютными путями. Шлюз требует TLS 1.3. Сессии хранятся в памяти один час; пароль задаётся владельцем, токен не включается в дистрибутив.

## Проверка на оборудовании
Подключить смартфон к Wi-Fi WEXUS, открыть «Устройство» → «Авторизация и защита», ввести пароль. Проверить доступ к списку файлов, отказ при неверном пароле, просроченном токене и недоверенном сертификате. Проверить недоступность прежнего HTTP API из Wi-Fi. Скопировать тестовые JPG/PDF/MP4, сравнить SHA-256 исходных и фактически сохранённых файлов с помощью `sha256sum` на Radxa и `adb shell sha256sum` для доступного пути Android. Проверить обрыв Wi-Fi при загрузке, отсутствие статуса успеха, состояние конечного и временного файлов. Проверку целостности отдельного скачиваемого файла приложение завершает до публикации файла в MediaStore; ZIP-папка не является отдельной проверкой каждого файла. При ошибке загрузки проверяйте содержимое сервера перед повторной записью. Не удаляйте исходники до независимой сверки.

## Публикация
В `docs/WEXUS_Financial_Model_36m.xlsx` находится прогноз на 36 месяцев; в `downloads/` — установочный APK. Схемы архитектуры: [diagrams/README.md](diagrams/README.md). Репозиторий проекта: https://github.com/Sinersy/WEXUS-Android. Пути приведены относительно корня репозитория. Не публикуйте ключи подписи, пароль, токены или закрытые ключи TLS.
