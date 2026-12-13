# ⚡ Home Load Optimizer

A web app that helps a household find better times to run its appliances, so the home never draws too much power at one moment. You enter your appliances and how long you use them, the app moves the flexible ones to calmer times of the day, and you get a clear report, graphs and a PDF.

Built with **Python** and **Streamlit**.

> **Live demo:**(https://8wuusxrh7didtfjtyjhuxg.streamlit.app/)
## Screenshots

_Add screenshots here. Put the images in a `screenshots/` folder and link them like this:_

```markdown
![Results page](screenshots/results.png)
```

## Features

- **Login and accounts.** Create an account, log in, and keep your own appliance list. Passwords are stored as salted hashes.
- **One-page flow.** Add appliances, click **Optimize**, and read the results below on the same page.
- **Smart rescheduling.** Flexible and cycle-based appliances are moved within a limit you choose (for example ±2 hours). Fixed appliances, such as a refrigerator, never move.
- **Peak load report.** Compares your highest power use before and after, and checks it against your sanctioned load.
- **Energy and bill estimate.** Daily and multi-day energy (kWh) and an estimated bill using slab rates.
- **11 graph types.** Area, bar, step, line, stacked area by appliance (before and after), pie, donut, energy per appliance, timeline, and peak comparison.
- **PDF reports.** Download a full report that includes the graph you selected, or a timetable-only PDF.
- **Report history.** Every optimization is saved to your account. Open older reports, download their PDFs, or delete them.
- **History backup and restore.** Download your history as CSV or JSON, and restore it later from the JSON file.
- **Works on a phone.** The layout adapts to small screens.

## How the optimizer works

1. A day is split into **96 time slots** of 15 minutes.
2. Each appliance adds its power (watts) to the slots it runs in.
3. Appliances are marked **flexible**, **cycle-based** or **fixed**. Fixed ones stay where they are.
4. The heaviest flexible appliances are placed first. Each is tried at every allowed start time within the shifting limit, and the start time with the best score is kept.
5. A few **refinement passes** then re-place each appliance to improve the result.
6. The score prefers, in this order: staying under the sanctioned load, a lower peak, and a smoother load across the day.

This is a simple greedy search, not a guaranteed best answer. It is fast and gives sensible schedules for a home.

## Getting started

### 1. Requirements

- Python 3.10 or newer
- The packages in `requirements.txt`

### 2. Install

```bash
git clone https://github.com/trishakarmakar0204-dot/Smart-electricity-bill-calculator-and-optimization-.git
cd Smart-electricity-bill-calculator-and-optimization-
python -m pip install -r requirements.txt
```

On Windows you can use `py -m pip install -r requirements.txt`.

### 3. Run

```bash
python -m streamlit run app.py
```

On Windows: `py -m streamlit run app.py`. The app opens at `http://localhost:8501`.

### Open it on your phone

Open the **Live demo** link at the top of this page in your phone's browser. It works on any network, including mobile data.

To run the app on your own laptop instead, start it and open the **Network URL** shown in the terminal. For that method both devices must be on the same Wi-Fi.



## Deploy for free

GitHub stores the code, and **Streamlit Community Cloud** runs it:

1. Push this project to a GitHub repository.
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **Create app**, choose this repository, set the main file to `app.py`, and click **Deploy**.

## Project structure

```text
Smart-electricity-bill-calculator-and-optimization-/
├── app.py                 # the whole app
├── requirements.txt       # Python packages
├── .streamlit/
│   └── config.toml        # colour theme
├── .gitignore             # keeps users.json out of GitHub
├── LICENSE
└── README.md
```

`users.json` is created automatically on first run. It holds accounts and saved reports, and it is listed in `.gitignore`. **Never upload it to GitHub.**

## Settings you can change

- **Appliances and power ratings:** the `APPLIANCES` dictionary at the top of `app.py`.
- **Electricity tariff:** the `calculate_bill` function. The slab rates in this project are **illustrative**. Replace them with your electricity provider's current tariff before relying on the bill estimate.
- **Sanctioned load, number of days and shifting limit:** in the sidebar of the app.

## Limitations

- The login system is meant for learning and small private use. Accounts live in a local `users.json` file, there is no password reset, and free hosting may erase the file when the app restarts. Use the **history backup** often. For a public service with real users, use a proper sign-in service and a database.
- Moving appliances lowers the **peak load**. It does not change the **total units used**, so the bill estimate stays the same. A time-of-day tariff would be needed to show bill savings from shifting.
- The slab limits are designed for about a month (30 days). For other day counts the bill is only a rough estimate.

## Ideas for the future

- Time-of-day tariffs, so shifting can show bill savings
- A database for accounts and history
- Sign in with Google
- More appliance types and custom appliances
- Weekly and seasonal profiles

## Tech used

[Streamlit](https://streamlit.io) · [pandas](https://pandas.pydata.org) · [Altair](https://altair-viz.github.io) · [Matplotlib](https://matplotlib.org) · [ReportLab](https://www.reportlab.com)

## License

Released under the MIT License. See the `LICENSE` file.

## Author

Made by **Your Name**. Feedback and suggestions are welcome through GitHub Issues.
