# Translator

A translator for Android that works without a connection. Everything it hears, sees and translates stays on the phone.

- Translates typed, pasted and selected text between English and Chinese, Filipino, Korean, Spanish and German, and works out by itself which of them it is. More than 50 other languages can be added.
- Listens, and writes down and translates what people say. There is a screen for two people who talk face to face, and one with live captions.
- Reads signs, labels and menus with the camera, and shows the English right in the picture.
- Translates clothing sizes between countries, shows how each size is said there, and compares men's, women's and kids' sizes.
- Keeps a history and starred phrases on the phone, reads translations aloud with the phone's own voices, and shows them in big letters to hold up to someone.

## Installing it

It needs a phone with Android 12 or newer.

1. On the phone, open the [newest version](../../releases/latest) and tap the file that ends in `.apk`.
2. Android asks whether the browser may install apps. Allow it, and install.
3. Open the app once with Wi-Fi on and download the languages, and what it needs for listening if you want that (about 1 GB). After that it works anywhere.

The app looks here for new versions by itself, and asks before it installs one.

## How every version is checked

[A set of checks](checks/check.py) looks every new version over, and [only when all of them pass](.github/workflows/check-and-publish.yml) can it be published, with the report next to it:

- It is signed with the app's own key, and the file is exactly the one that `update.json` describes.
- It asks for no other permissions than the microphone, the camera, the internet for languages and updates, and installing its own updates.
- It is closed to other apps, apart from the ways in that it is meant to have.
- It knows no other places on the internet than Google's for languages, Hugging Face's for listening, and this page for new versions.
- The ready-made program parts in it are the same, byte for byte, as the ones that their makers publish.
- None of its libraries has a security problem listed at [osv.dev](https://osv.dev).
- ClamAV finds no malware in it.
- It holds no personal details, keys or file locations.

The app does its own checks too. It installs an update only when the checksum is right and it is signed with the same key, which has this SHA-256 fingerprint:

```
FE:8B:89:8E:85:51:64:DD:79:20:2D:90:8A:7C:7B:92:27:97:7B:26:F3:C5:41:B8:70:24:99:26:6F:56:C8:A9
```

## Privacy

What you type, say, translate and save stays on the phone. There are no accounts and no ads. The microphone and the camera are on only while the app shows that it listens or looks. It never saves or sends the sound or the pictures.

Google's ML Kit makes the translations and reads the pictures, and it runs on the phone. When there is a connection, ML Kit sends Google figures about how it performs: how fast it is, any errors, which languages are used, how long the texts and how large the pictures are, the version of the app with a number for the installation, and the phone's kind, languages, country, time zone, phone company and whether it is on Wi-Fi. It doesn't send the words or the pictures. [Google explains it here](https://developers.google.com/ml-kit/android-data-disclosure).

## Credits

Translations and reading of pictures by [Google ML Kit](https://developers.google.com/ml-kit). Speech is written down by [Whisper](https://github.com/openai/whisper) from OpenAI, in files made by [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx). [Silero VAD](https://github.com/snakers4/silero-vad) hears where someone pauses, and [ONNX Runtime](https://github.com/microsoft/onnxruntime) runs both. The letters are [Nunito](https://github.com/googlefonts/nunito). The app lists all the open-source work it builds on under Settings, Privacy and credits.
