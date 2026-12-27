<p align="center"><img src="design/logo.png" width="120" alt="Bawk's logo: a hen made of dots"></p>

# Bawk

Free dictation that learns how you write and stays on your device. Press a shortcut, talk, and
the words are typed where your cursor is, in any app.

A free alternative to Wispr Flow for Windows and Android: no account, no subscription, no word
limit, and nothing you say goes to a server.

**[⬇ Download Bawk](https://github.com/dominic-salas/bawk/releases/latest)**

Windows 10 or 11 (64-bit), 4 GB of memory. Android 11 or newer, 64-bit ARM. The first start
downloads the speech model once (501 MB, about 650 MB on disk). After that it works offline.

<img src="docs/bar.png" width="520" alt="The bar with the words heard so far: meeting moved to Thursday, please tell Kathryn">

<img src="docs/home.png" width="720" alt="Bawk's window on Windows, with the shortcut, a box to try it in and things you can say">

## What it does

- **Types anywhere.** Mail, chats, documents, browsers. If the text can't be typed,
  Bawk keeps it: on Windows it types it the next time you start it, on Android it copies it.
- **Keeps up with you.** On Windows Bawk reads along while you talk. The words appear in a small
  see-through bar as you say them, and the text is typed right after you stop. On a 4-core PC with
  a computer voice, a 14-second dictation was typed 0.3 to 0.6 seconds after the last tap. Android
  phones with 8 GB of memory or more show the words next to the bubble.
- **Cleans up what you say.** It drops "um" and repeated words, understands "at two, no, three"
  and "it's not, it doesn't work", and writes numbers, times, prices and spoken lists the usual
  way.
- **Writes for the place.** Full sentences in email, lighter ones in chats. You pick the style for
  chats, work, email and everything else, and can set single programs apart (Windows) or single
  apps (Android).

  <img src="docs/style.png" width="640" alt="The Style page: how the same sentence is written in chats, work and email">

- **Learns from your fixes.** Correct a word where Bawk typed it. After the second time Bawk gets
  it right by itself. You can see everything it learned, and erase it.
- **Knows your names.** Add the names and terms you use, and Bawk writes them your way. On Windows it
  also listens for them: in a test with computer voices and 20 unusual names, names in the
  list came out right 53% of the time, against 33% without it.
- **Takes it back.** Say "undo" to remove or restore what Bawk typed, and "make it formal" or
  "make it casual" to change it.
- **Saves typing.** Say "my address" and it types a text you saved.

## Who it is for

People who would rather talk than type, and don't want a subscription or their voice on somebody
else's computer. It is made for English.

If you need other languages, a Mac or Linux, or a choice of speech models, look at
[Handy](https://github.com/cjpais/Handy), which is free and offline too.

## Install

### Windows

1. Get `Bawk-<version>-setup.exe` from the [latest release](https://github.com/dominic-salas/bawk/releases/latest)
   and run it. It installs for you only and needs no administrator.
2. The installer isn't code-signed, so Windows may show "Windows protected your PC". Choose **More
   info**, then **Run anyway**. To check the file first, compare its SHA-256 with `SHA256SUMS.txt`
   on the release page.
3. Bawk opens and walks you through the microphone, the speech model and the shortcut
   (**Ctrl + Alt + B** unless you pick another one).

Press the shortcut to start and again to stop, or hold it while you talk.

### Android

1. Get `Bawk-<version>.apk` from the [latest release](https://github.com/dominic-salas/bawk/releases/latest)
   on your phone and open it. Android asks once whether your browser may install apps.
2. Open Bawk and follow the steps. It needs the microphone, and the accessibility service to see
   that you are in a text box and to type into it.
3. If Android says the setting is restricted, open the phone's settings, Apps, Bawk, the menu in
   the corner, and choose **Allow restricted settings**.

A small bubble shows when you are in a text box. Tap it, talk, tap again.

## What it can't do

- English only.
- Names are the hard part. Also with the name in your list, some still come out wrong.
- It hasn't been tested with enough people to say how well it copes with accents. If it does badly
  for you, [tell me](https://github.com/dominic-salas/bawk/issues/new?template=bug.yml).
- On Windows it does not type into programs that run as administrator, and stays off in games
  unless you allow it.
- Undo can only help where the program shows its text to Windows or Android. Most do.
- The speech model takes up to 1 GB of memory while in use, and lets go of it after ten quiet
  minutes. The first words after that take a few seconds more to appear, because it loads while you
  talk. On a PC with 8 GB or more, "Stay ready" in Settings keeps it loaded.
- The styles follow fixed rules, not an AI. They never make up words, and they don't rewrite your
  sentences either.

## Privacy

Sound is turned into text on your device and is never sent. The history, what Bawk learned
and your settings stay there too. Bawk goes online for one thing, the speech model, which comes from
GitHub. There are no statistics and no crash reports. What Bawk reads on your screen, what happens to
the sound, and how it stays out of password boxes is in [PRIVACY.md](PRIVACY.md).

## Help

- [Common problems](docs/common-problems.md)
- [Report a bug](https://github.com/dominic-salas/bawk/issues/new?template=bug.yml) or
  [ask for a feature](https://github.com/dominic-salas/bawk/issues/new?template=request.yml). Both are
  also in Bawk under Help.
- [What changed](CHANGELOG.md)

## How it works

NVIDIA's Parakeet Unified speech model (0.6B, English) runs on the processor: on
Windows through [ONNX Runtime](https://onnxruntime.ai), on Android through
[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx). Fixed rules then turn what was heard into what
you would have typed: `windows/bawk/rules` and `windows/bawk/style` on Windows, `android/core` on
Android. The words that Android shows while you talk come from a second, much smaller NVIDIA model, so
they can differ from what is typed. The rules on both sides are checked with the same 2,000 examples. How to build it is in
[CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Bawk is free under the [MIT licence](LICENSE). The speech model and the parts it is made of have
their own, in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

Bawk is not made by, connected with or endorsed by Wispr. Wispr Flow is a name of its owner.

<sub>Bawk is free. If you want to support it: [Ko-fi](https://ko-fi.com/dvsalas) or [Patreon](https://www.patreon.com/dvsalas).</sub>
