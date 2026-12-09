[app]
title = SkySense
package.name = skysense
package.domain = org.ali
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
version = 2.0
requirements = python3,kivy==2.3.1,requests,urllib3,chardet,charset-normalizer,idna,certifi
orientation = portrait
fullscreen = 0

android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
