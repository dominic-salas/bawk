# Contributing

Bug reports and ideas help the most. For a larger change, open an issue first, so that you don't
build something that won't fit.

Please read the [conduct page](CODE_OF_CONDUCT.md) too.

Please never put real dictated text, names or addresses of people in an issue, a test or a screenshot.

## Windows

Needs [uv](https://docs.astral.sh/uv/). In the folder `windows`:

```
uv sync
uv run python -m bawk
uv run pytest
uv run ruff check . ; uv run ruff format --check . ; uv run mypy
```

`powershell -File package\build.ps1` makes the installer and the Microsoft Store package in
`windows\dist`. It also needs Inno Setup 6 and the Windows SDK.

## Android

Needs JDK 21 and the Android SDK. In the folder `android`:

```
./get-speech-engine.sh
./gradlew test lint assembleDebug
```

## The writing rules

They exist twice, in Python (`windows/bawk/rules`, `windows/bawk/style`) and in Kotlin
(`android/core`). Change both. `cleanup-cases.json` and `restart-cases.json` are the same on both
sides and keep them equal. The main rule: when it is not clear what was meant, leave the words alone.
