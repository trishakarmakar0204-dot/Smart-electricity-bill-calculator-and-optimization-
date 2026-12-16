# ⚡ Home Load Optimizer

A web app that helps a household find better times to run its appliances, so the home never draws too much power at one moment. You enter your appliances and how long you use them, the app moves the flexible ones to calmer times of the day, and you get a clear report, graphs and a PDF.

Built with **Python** and **Streamlit**.

> **Live demo:** https://8wuusxrh7didtfjtyjhuxg.streamlit.app/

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
- **Energy and bill estimate.** Daily and multi-day energy (kWh) and an estimated bill. Choose **Domestic Urban** or **Domestic Rural** to use the matching slab rates.
- **Sanctioned load in kVA.** Enter your sanctioned load in kVA, with an optional power factor to convert it to watts.
- **Custom wattage.** Every appliance has a standard power rating, and you can type your own value for any appliance.
- **11 graph types.** Area, bar, step, line, stacked area by appliance (before and after), pie, donut, energy per appliance, timeline, and peak comparison.
- **PDF reports.** Download a full report that includes the graph you selected, or a timetable-only PDF.
- **Report history.** Every optimization is saved to your account. Open older reports, download their PDFs, or delete them.
- **History backup and restore.** Download your history as CSV or JSON, and restore it later from the JSON file.
- **Dark and bright mode.** Switch the look with one toggle.
- **Works on a phone.** The layout adapts to small screens, with a clear menu button for the settings.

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
git clone https://github.com/YOUR-USERNAME/home-load-optimizer.git
cd home-load-optimizer
python -m pip install -r requirements.txt
```

On Windows you can use `py -m pip install -r requirements.txt`.

### 3. Run

```bash
python -m streamlit run app.py
```

On Windows: `py -m streamlit run app.py`. The app opens at `http://localhost:8501`.

### Open it on your phone (same Wi-Fi)

When the app starts, the terminal prints a **Network URL**, for example `http://192.168.1.20:8501`. Open that address in your phone's browser. Both devices must be on the same Wi-Fi network, and your firewall must allow Python on private networks.

## Deploy for free

GitHub stores the code, and **Streamlit Community Cloud** runs it:

1. Push this project to a GitHub repository.
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **Create app**, choose this repository, set the main file to `app.py`, and click **Deploy**.

## Project structure

```text
home-load-optimizer/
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
- **Electricity tariff:** the `URBAN_SLABS` and `RURAL_SLABS` lists at the top of `app.py`. Each pair is `(upper limit of the slab in units, rate in Rs per unit)`. Check them against your provider's current tariff order before relying on the bill estimate. Set `FIXED_CHARGE` if you want to add a fixed amount to every bill.
- **Connection type, sanctioned load (kVA), power factor, number of days and shifting limit:** in the sidebar of the app.

## Limitations

- The login system is meant for learning and small private use. Accounts live in a local `users.json` file, there is no password reset, and free hosting may erase the file when the app restarts. Use the **history backup** often. For a public service with real users, use a proper sign-in service and a database.
- Moving appliances lowers the **peak load**. It does not change the **total units used**, so the bill estimate stays the same. A time-of-day tariff would be needed to show bill savings from shifting.
- The bill is the **energy charge only**. Fixed charges, duties and taxes are not included. The slab limits are applied to the total units of the chosen number of days, so check that they suit the billing period you use.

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

## Contributors

Sayan Mondal (120016254034)
Shubham Singha (120016254035)
Trisha Karmakar (120016254053)
Shibam Choudhury (2507152)

