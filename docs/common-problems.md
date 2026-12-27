# Common problems

## Windows

**"Windows protected your PC" when installing.** The installer isn't code-signed. Choose **More info**,
then **Run anyway**. To be sure of the file, compare its SHA-256 with `SHA256SUMS.txt` on the release
page: `Get-FileHash Bawk-1.1.0-setup.exe` in PowerShell.

**Nothing happens when I press the shortcut.** Look for the hen near the clock, also behind the small
arrow. If it isn't there, open Bawk from the Start menu. If another program uses the same shortcut,
Bawk says so under Settings, where you can pick another one.

**"The mic is silent".** Under Settings, pick the microphone and watch the level while you talk. If it
stays empty, open Windows' settings, Privacy & security, Microphone, and allow desktop apps.

**"No text box".** Bawk types only where letters become text. Click a text box and start it again: it
kept your words. After a second time without a box, say "type that again" in one.

**"Your words are kept".** Some programs don't tell Windows what has the keyboard. Click where the
text should go and start Bawk again, and it types there.

**It types in one program but not in another.** Windows does not let a normal program type into one
that runs as administrator. Bawk also stays off in games until you change that under Settings.

**A name keeps coming out wrong.** Add it under Words. Under "Sounds like" you can enter what Bawk
types instead of it.

**The window stays empty or doesn't open.** It needs Microsoft Edge WebView2, which is part of Windows
11 and of most Windows 10 PCs. You can get it from Microsoft.

**The download of the speech model stops.** Start it again: it goes on where it stopped. It needs
1.3 GB of room while it unpacks.

## Android

**The switch for the accessibility service is grey.** Android does this for apps from outside its
store. Open the phone's settings, Apps, Bawk, the menu in the corner, **Allow restricted settings**.

**The bubble is gone after a while.** Some phones stop apps to save power. Open Bawk; it shows how to
keep it running.

**The bubble doesn't show in a text box right after Bawk was updated.** Leave the app you are in and
come back to it.
