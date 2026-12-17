# WEXUS Eclipse 1.2.0 — Android Studio

Android 10+, SDK 35, Java 17, AGP 8.7.3, Gradle 8.9. Служба `TransferService` выполняет передачу отдельных файлов вне WebView, поддерживает сессии загрузки, Range-скачивание и проверку SHA-256. Для работы нужен HTTPS-шлюз 1.2.0 и доверенный сертификат устройства.

## Сборка

1. Установите Android Studio, Android SDK Platform 35 и JDK 17. Откройте каталог `android-studio`.
2. После изменения исходного интерфейса из корня репозитория выполните `python3 bundle.py` и скопируйте `assets/bundled.html` в `android-studio/app/src/main/assets/bundled.html`.
3. Выполните Gradle sync, затем Build APK(s) или `gradle assembleDebug` (Gradle 8.9). На macOS можно использовать `bash build-mac.sh` из этого каталога.
4. APK: `app/build/outputs/apk/debug/app-debug.apk`. При несовпадении ключей подписи обновление поверх предыдущей сборки невозможно: сначала сохраните данные.

См. [развёртывание](../docs/BUILD.md), [API](../docs/API.md), [протокол испытаний](../docs/TESTING.md). Автотесты Go и JavaScript пройдены; сборка Android 1.2.0 и аппаратная приёмка выполняются в Android Studio и на оборудовании. В `downloads` находится APK 1.1.0, а не 1.2.0.
