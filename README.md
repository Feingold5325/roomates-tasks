# Roommates Chores & Repairs Manager

[עברית](README.he.md)

A system that manages the work in a shared apartment. Built as a team project for an Information Systems course. The user interface is in Hebrew.

- **Weekly chore rotation:** a fixed, fair rotation of the regular chores (floors, shower, kitchen, trash, dusting). The rotation is calculated in code, with no AI.
- **New requests:** a roommate describes a problem in free text ("the kitchen tap is dripping"). The AI (Gemini) classifies the request: category, who is responsible, urgency and effort, and drafts a short text. Fixed code checks that the answer is valid, and then:
  - **Landlord's responsibility:** a draft message, ready to send, is saved.
  - **Roommates' responsibility:** the task is assigned to the roommate with the lowest score this month, with a due date.
  - **Unclear:** the system asks for the request to be rephrased.
- **Message for the WhatsApp group:** includes the chore rotation, the "urgent tasks" and a reminder to send the messages to the landlord.

---

## The easy way: the cloud site

**https://roomates-tasks.streamlit.app** Open it in a browser and use it, with nothing to install.

- The site runs on Streamlit Community Cloud (free), from the code in this repository. The AI key is stored in the site's secret settings.
- **Limitation:** the data on the site is temporary. If the site is not used for a few days it "falls asleep", and on the next visit you click a button to wake it up. Once it wakes up, the data is reset. The site is meant for demos. For regular use in the apartment, run it on a computer, following the instructions below.

---

## Running it on your computer (Windows), first time

### 1. Install Python

Download it from https://www.python.org/downloads and install version 3.10 or later.
**Important:** on the first screen of the installer, check ✔ **"Add python.exe to PATH"**.

### 2. Install the interface

Open a PowerShell window in the project folder (in File Explorer: right-click the folder → "Open in Terminal") and run:

```
python -m pip install -r requirements.txt
```

### 3. Get a free Gemini key

1. Go to https://aistudio.google.com/apikey with a Google account.
2. Click **Create API key** and copy the key.
3. In the project folder, copy the file `.env.example` to a new file named `.env`.
4. Open `.env` in Notepad and replace `paste_your_key_here` with the key.

The key is personal. Never share or submit the `.env` file.

### 4. Open the system

**Double-click `start_ui.bat`.** The browser opens by itself after a few seconds, at http://localhost:8501.
Keep the black window open while you use the system. Close it to shut the system down.

---

## How to use it (in the interface)

| Tab | What you do there |
|---|---|
| 📝 New request | Choose who is reporting, describe what happened and click "Send". It is handled right away. |
| 👤 My tasks | Choose a roommate to see their chores and open tasks. When done, click "✔ Done". |
| 📅 Weekly rotation | Who does what this week, urgent tasks, a ready WhatsApp message and a "when is my turn" table. |
| 📋 Repairs and tasks | All requests and their status. A request under manual review can be sent to the AI again or cancelled. |
| ✉️ Messages to the landlord | Messages ready to copy. After sending, click "Marked as sent". |
| 🏆 Score | How many points each roommate has earned this month. Whoever has the fewest gets the next task. |

---

## Running from the command line (no interface)

```
python main.py weekly                                  Rotation for the current week
python main.py requests                                Handle all new requests in the inbox
python main.py requests --inbox test_inputs/run2_mixed.csv --output-dir runs/my_test
python main.py requests --note "a note for the run log"
python evaluate.py                                     Accuracy check against expected answers
python -m unittest discover tests -v                   Automated code tests
```

- `--output-dir`: output is written to a separate folder, and the real data is not changed.
- Every run is recorded in `output/run_log.csv`.

---

## Folder structure

| Path | Contents |
|---|---|
| `data/` | **Input:** roommates (`roommates.csv`), regular chores (`weekly_chores.csv`), request inbox (`requests_inbox.csv`) |
| `output/` | **Output in a fixed format:** weekly assignment, task log, messages to the landlord, scores, run log, AI response log, WhatsApp message |
| `prompts/` | The system prompt by version, and `CHANGELOG.md` with the reasons for each change |
| `src/` | The code: `rotation` (rotation), `assignment` (assignment and scoring), `validator` (validity checks), `ai_classifier` (call to Gemini), `pipeline` (connects the steps) |
| `test_inputs/` | Input files for the documented runs, and expected answers |
| `runs/` | Results of the documented runs and the accuracy check |
| `docs/` | Development log (`dev_log.md`) and run summary (`runs.md`) |
| `tests/` | Automated tests |

To change the roommates or the regular chores, edit the files in `data/`. You can edit them in Excel and save them as CSV UTF-8.

---

## Privacy and limitations

- **Only the request text** is sent to the AI: no names, scores or other details. On the free tier, Google may use the text to improve its models, so don't write personal information in a request.
- The free tier limits the number of requests per minute and per day. If the main model is busy, the system switches automatically to a backup model. A request that failed because of a technical error is sent again on the next run.
- Each request is handled as one task. If there are two problems, send two separate requests.
