# WEXUS Android 1.0.2 — проект стандартной сборки

Исходный клиент версии 1.0.1 перенесён в отдельный проект Android Studio (Java, WebView, Vue 3). Добавлена диагностика запуска и завершения процесса WebView. Десктопный контракт API и адрес 192.168.50.1 сохранены. Сборка Gradle в текущей среде не выполнялась: Android SDK отсутствует.

## Сборка
1. Установите Android Studio. Через SDK Manager установите Android SDK Platform 35, SDK Build-Tools и Platform-Tools. Для AGP 8.7.3 требуется Gradle 8.9 и JDK 17 или совместимый JDK (например, встроенный JDK 21 Android Studio).
2. Откройте корневую папку проекта. Если IDE требует Gradle, выберите Gradle 8.9. Либо на macOS выполните `bash build-mac.sh` из корня проекта после установки SDK. Скрипт загрузит официальную версию Gradle 8.9 и сверит SHA-256 по официальному файлу контрольной суммы.
3. Выполните Build > Generate App Bundles or APKs > Generate APKs (в других версиях IDE: Build APK(s)). Или `gradle assembleDebug` с Gradle 8.9.
4. APK: `app/build/outputs/apk/debug/app-debug.apk`. Удалите предыдущую сборку с телефона: стандартный debug-ключ отличается от ключа старой сборки. Файлы на SSD этим не затрагиваются.

## Диагностика
Включите USB-отладку, подключите телефон, подтвердите разрешение на отладку. Запустите WEXUS, дождитесь вылета, затем выполните `adb logcat -b crash -d`. В Android Studio: Logcat, фильтр `package:app.wexus.mobile is:crash`. Сохраните относящийся к WEXUS фрагмент с FATAL EXCEPTION и Caused by. Не отправляйте посторонние журналы или личные данные.

## Исходники
`frontend/assets` — редактируемый Vue-интерфейс и адаптер API. После правок выполните `python3 frontend/bundle.py` и скопируйте `frontend/assets/bundled.html` в `app/src/main/assets/bundled.html`. Тест JS-адаптера (с имитацией сервера и Android bridge): `node frontend/test_api.cjs`. Тест не проверяет работу нативных Android API.

Первые испытания с SSD проводите в отдельной тестовой папке. Операции удаления настоящие, сервер использует незашифрованный HTTP.
