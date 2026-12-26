# Translator

A translator for Android that works without a connection. Everything it translates stays on the phone.

- Translates typed, pasted and selected text between English and Chinese, Filipino, Korean, Spanish and German, and works out by itself which of them it is. More than 50 other languages can be added.
- Translates clothing sizes between countries, shows how each size is said there, and compares men's, women's and kids' sizes.
- Keeps a history and starred phrases on the phone, reads translations aloud with the phone's own voices, and shows them in big letters to hold up to someone.

## Installing it

It needs a phone with Android 12 or newer.

1. On the phone, open the [newest version](../../releases/latest) and tap the file that ends in `.apk`.
2. Android asks whether the browser may install apps. Allow it, and install.
3. Open the app once with Wi-Fi on and download the languages. After that it works anywhere.

The app looks here for new versions by itself, and asks before it installs one.

## How every version is checked

A new version starts as a draft that nobody else can see. [A set of checks](checks/check.py) looks it over, and [only when all of them pass](.github/workflows/check-and-publish.yml) is it published, with the report next to it:

- It is signed with the app's own key, and the file is exactly the one that `update.json` describes.
- It asks for no other permissions than the internet, for languages and updates, and installing its own updates.
- It is closed to other apps, apart from the ways in that it is meant to have.
- The ready-made program parts in it are the same, byte for byte, as the ones Google publishes.
- None of its libraries has a security problem listed at [osv.dev](https://osv.dev).
- ClamAV finds no malware in it.
- It holds no personal details, keys or file locations.

The app does its own checks too. It installs an update only when the checksum is right and it is signed with the same key, which has this SHA-256 fingerprint:

```
FE:8B:89:8E:85:51:64:DD:79:20:2D:90:8A:7C:7B:92:27:97:7B:26:F3:C5:41:B8:70:24:99:26:6F:56:C8:A9
```

## Privacy

What you type, translate and save stays on the phone. There are no accounts and no ads.

The translations are made by Google's ML Kit, which runs on the phone. When there is a connection, ML Kit sends Google figures about how it performs, the kind of phone, and which languages are used. It doesn't send the text. [Google explains it here](https://developers.google.com/ml-kit/terms).

## Credits

Translations by [Google ML Kit](https://developers.google.com/ml-kit/language/translation). The letters are [Nunito](https://github.com/googlefonts/nunito). The app lists all the open-source work it builds on under Settings, Privacy and credits.
