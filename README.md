# LookUp

> You showed up. LookUp makes sure you don't miss what matters.

LookUp is a lightweight classroom companion for students who are present for attendance but busy with their own work. It listens to the lecture and shows a small, quiet alert on your screen when something important happens - so you know when to **look up**.

## How it works

LookUp sorts what the instructor says into three levels:

| Level | When | Examples |
|-------|------|----------|
| 🔴 Red | Act now | Attendance, quiz, Canvas submission, exam dates |
| 🟡 Yellow | Heads up | "Any volunteers?", "Raise your hand" |
| 🟢 Green | Good to know | Homework walkthrough, examples, common bugs |

When something matches, a small card appears with the **whole sentence**, so you know what was said. The card folds into a small dot when you don't need it.

- **Got it** — mark an alert as seen
- **● ● ●** — unread red / yellow / green; click one to see that list
- **History** — every alert from this session, newest first
- **← Catch up** — back to what's happening now
- **Pause** — stop listening for a while
- Drag the window anywhere you like; LookUp remembers where you put it

## Privacy first

- Runs entirely on your device — no internet needed while listening
- No audio recordings are saved
- Uses simple keyword matching, **NO AI** service

## Getting started

Tested with Python 3.11.

**1. Get the code**

```bash
git clone https://github.com/nowtrace/LookUp.git
cd LookUp
```

**2. Set up Python**

```bash
conda create -n lookup python=3.11 -y
conda activate lookup
pip install -r requirements.txt
```

**3. Download the speech model (~40 MB)**

```bash
mkdir -p models && cd models
curl -LO https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
unzip vosk-model-small-en-us-0.15.zip
cd ..
```

**4. Run**

```bash
python lookup.py                   # listen to the microphone
python lookup.py lecture.wav 5     # or test with a recording, 5x faster
```

The first time, it will ask for microphone access, click **Allow**.

## Make it yours

Open `keywords.json` (or click **Edit keywords** in LookUp) and add the words your instructors use:

```json
{
  "red": ["attendance", "quiz", "exam"],
  "yellow": ["volunteer", "raise your hand"],
  "green": ["homework", "example"]
}
```

Tips:
- Short, common words work best. Speech recognition can mishear longer phrases
- Plurals are matched automatically (`hand` also catches `hands`)
- Add your own name to `red` so you know when you're called on
- Changes apply right away, no restart needed

## Disclaimer

- **Check your classroom rules.** LookUp processes audio locally and saves no recordings, but it still listens to the lecture. Make sure your instructor and institution allow this before you use it.
- **No guarantees.** LookUp is a helper, not a safety net. Speech recognition can miss or misread things. We are not responsible for any attendance, quiz, deadline, exam, or other event you miss. Stay responsible for your own classes.
- **Use at your own risk.** This software is provided "as is", without warranty of any kind. See [LICENSE](LICENSE).

## Contributing

Contributions are welcome! Feel free to open an issue for ideas or bugs, or submit a pull request.

## License

[MIT](LICENSE)
