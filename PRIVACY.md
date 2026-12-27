# Privacy

Bawk has no account, no server and no statistics. It collects nothing.

**What you say.** The microphone is on only between the start and the end of a dictation, or while
you test it in Bawk's window. The sound is turned into text on your device.

- On Windows the sound is only ever in memory, and gone after the dictation. Bawk turns it into text
  while you are still talking, and shows the words so far in its bar. They are not saved or logged,
  and Bawk asks Windows to leave the bar out of screenshots and shared screens. You can switch the
  words off in Settings.
- On Android, phones with 8 GB of memory or more also show the words so far next to the bubble. They
  are not saved or logged, and like anything on the screen they appear in a screenshot. You can
  switch them off in Settings.
- On Android the sound is also written to a private file of the app while you talk, so that a mistake in
  writing it out doesn't cost you your words. The file is deleted as soon as the text is there. If a
  dictation fails, its recording stays in the history so that you can try again, until you do or
  delete it. With the history switched off it is deleted when the Retry button goes away.

**What Bawk types.** It is kept in the history on your device so you can copy it again: the last 500
texts, with the program or app each one was for. You can delete them one by one or all together, and
switch the history off, which deletes them all.

- On Android the history also holds the words as they were first heard, the earlier versions of a
  text you changed by voice, text that your dictation replaced, so that undo can bring it back, and
  texts that could not be typed.
- On Windows, and on Android with the history off, what undo needs is only in memory, until Bawk
  closes. That includes text of yours that a dictation replaced.
- Words that could not be typed are kept on Windows for up to ten minutes, in memory only. Words
  that found no text box twice, and the last ones typed, stay there until Bawk closes, for "type
  that again". On Android words that could not be typed are copied to the clipboard, and so are words when Bawk can't tell whether they
  appeared.

**What Bawk reads.** To put a space or a capital where it belongs, to undo, and to learn from a word
you fix, Bawk reads the text box you dictate into. Of what it reads to learn, it keeps only the
words that you fixed. It also looks at which program or app is in front, to pick the style: on
Windows by its file name and window title. The window title and the text before the cursor also help
it to spell names the same way, and are not kept.

On Android the accessibility service is what lets Bawk do this. It uses it to:

- see that you are in a text box, type there, and undo;
- see which app is open and, in a browser, the address of the page, to pick the style;
- read the other text on the screen of that app while you dictate, to spell names the same way. This
  text is used for that dictation and not kept. "Use text on screen" in Settings switches it off;
- press the Send button of a chat, only when you say "press send";
- notice your talk key, if you chose one.

**Only text boxes.** On Windows Bawk asks the program in front, when you start and before and while
it types, whether a text box has the keyboard. Anywhere else, such as in a video player, it types
nothing. Games are not asked.

**Password boxes.** Bawk does not start in a box for a password, PIN, code or card number, and
checks the box again before and while it types. It goes by what the program says of the box, and by
its label.

- On Windows, if a program hasn't answered after a quarter of a second, the microphone goes on, and
  what it heard is thrown away if the box turns out to be for a password. If a program never says
  what kind of box it is, Bawk types nothing until you start it a second time.
- On Android it also leaves such boxes out when it reads the screen, and stops listening when the
  cursor goes to one.
- A box that is not marked as a password, and whose label doesn't say what it is for in words that
  Bawk knows, can't be told apart from any other. It knows mostly English ones.

**What Bawk learns.** Your words, short forms and settings are in a file on your device. On Windows
a second file has only your words, for the speech model. You can see and erase what Bawk learned,
and switch learning off.

**Damaged files.** If Bawk can't read its settings any more, or on Android its history, it sets the
file aside in its own folder and starts a new one, so that nothing is lost. Clearing the history on
Android, and "Forget everything Bawk learned" on Windows, delete that copy too. A damaged settings
file on Android stays until you clear the app's data or uninstall it.

**The internet.** Bawk downloads the speech model once, from its own page on GitHub. GitHub sees your
internet address when that happens, as with any download, under [its own privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
Links under Help open in your browser and carry nothing you dictated.

**The log.** On Windows Bawk writes to a small file on your PC when it starts, when it could not do
something, and why, without any of your words. It is never sent. You can attach it to a bug report
yourself. On Android notes about what went wrong go to the phone's own system log, also without your
words.

**Where it is.** On Windows, `%LOCALAPPDATA%\Bawk`; the uninstaller offers to delete it. The version
from the Microsoft Store has a folder of its own, which Windows deletes when you uninstall it. "Open
the folder" in Settings shows it. On Android, inside the app; it goes when you uninstall Bawk.

Questions: [open an issue](https://github.com/dominic-salas/bawk/issues).
