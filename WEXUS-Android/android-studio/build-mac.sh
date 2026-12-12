#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ -z "${JAVA_HOME:-}" && -d '/Applications/Android Studio.app/Contents/jbr/Contents/Home' ]]; then
 export JAVA_HOME='/Applications/Android Studio.app/Contents/jbr/Contents/Home'
fi
export ANDROID_HOME="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
if [[ ! -f "$ANDROID_HOME/platforms/android-35/android.jar" ]]; then
 echo 'Установите Android SDK Platform 35 через Android Studio > SDK Manager.' >&2; exit 1
fi
G="$HOME/.gradle/wexus-tools/gradle-8.9"
if [[ ! -x "$G/bin/gradle" ]]; then
 mkdir -p "$(dirname "$G")"
 D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
 URL=https://services.gradle.org/distributions/gradle-8.9-bin.zip
 curl --fail --location --retry 2 "$URL" -o "$D/gradle.zip"
 curl --fail --location --retry 2 "$URL.sha256" -o "$D/gradle.sha256"
 EXPECTED=$(tr -d '[:space:]' < "$D/gradle.sha256")
 ACTUAL=$(shasum -a 256 "$D/gradle.zip" | awk '{print $1}')
 [[ "$EXPECTED" == "$ACTUAL" ]] || { echo 'Ошибка контрольной суммы Gradle' >&2; exit 1; }
 unzip -q "$D/gradle.zip" -d "$(dirname "$G")"
fi
"$G/bin/gradle" assembleDebug
printf '\nAPK: %s/app/build/outputs/apk/debug/app-debug.apk\n' "$PWD"
