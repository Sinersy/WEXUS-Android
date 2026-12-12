# Установка и сборка WEXUS Android

## Испытанный APK

Файл: [WEXUS-Android-v1.0.3-test.apk](../downloads/WEXUS-Android-v1.0.3-test.apk). Контрольная сумма установочного пакета приведена в [SHA256SUMS](../downloads/SHA256SUMS). Эта сумма относится к APK, а не к файлам, переданным на SSD.

## Сборка версии 1.0.3

Требуется Python 3 и пакет `cryptography`. Из корня репозитория:

```bash
python3 -m pip install cryptography
python3 build.py
python3 check_dex.py WEXUS-Android.apk
```

Скрипт объединяет ресурсы `assets`, формирует AndroidManifest.xml и classes.dex, затем упаковывает и подписывает APK. Создаётся новый закрытый ключ при его отсутствии. Не публикуйте `signing-key.pem`, сертификаты сборки и файлы keystore. Новый APK не обязан побайтно совпадать с опубликованным из-за другой подписи. Если подпись изменилась, удалите старое приложение перед установкой. Данные на внешнем накопителе этим не затрагиваются.

## Стандартный проект Android Studio (альтернативный)

В `android-studio/` находится отдельная версия 1.0.2 (Java, Gradle, WebView), а не исходная оболочка испытанного APK. Для неё требуется SDK Platform 35, JDK 17 или совместимый JDK, Gradle 8.9 и AGP 8.7.3. Подробные команды приведены в [README проекта](../android-studio/README.md). Работоспособность этой альтернативной сборки на телефоне отдельно не подтверждена.

## Проверки разработчика

```bash
node test_api.cjs
python3 check_dex.py downloads/WEXUS-Android-v1.0.3-test.apk
```

Node.js с поддержкой Fetch API (например, Node.js 22). `test_mobile.py` требует Python Playwright и Chromium по пути `/usr/bin/chromium` (при другой ОС измените путь). Браузерный тест использует имитацию сервера и файлового моста и не заменяет испытания нативных функций Android.
