###⚡ Home Load Optimizer
A web app that helps a household find better times to run its appliances, so the home never draws too much power at one moment. You enter your appliances and how long you use them, the app moves the flexible ones to calmer times of the day, and you get a clear report, graphs and a PDF.

Built with Python and Streamlit.

Live demo: add your Streamlit link here after you deploy

###Features
Login and accounts. Create an account, log in, and keep your own appliance list. Passwords are stored as salted hashes.
One-page flow. Add appliances, click Optimize, and read the results below on the same page.
Smart rescheduling. Flexible and cycle-based appliances are moved within a limit you choose (for example ±2 hours). Fixed appliances, such as a refrigerator, never move.
Peak load report. Compares your highest power use before and after, and checks it against your sanctioned load.
Energy and bill estimate. Daily and multi-day energy (kWh) and an estimated bill using slab rates.
11 graph types. Area, bar, step, line, stacked area by appliance (before and after), pie, donut, energy per appliance, timeline, and peak comparison.
PDF reports. Download a full report that includes the graph you selected, or a timetable-only PDF.
Report history. Every optimization is saved to your account. Open older reports, download their PDFs, or delete them.
History backup and restore. Download your history as CSV or JSON, and restore it later from the JSON file.
Works on a phone. The layout adapts to small screens.

###How the optimizer works
1.A day is split into 96 time slots of 15 minutes.
2.Each appliance adds its power (watts) to the slots it runs in.
3.Appliances are marked flexible, cycle-based or fixed. Fixed ones stay where they are.
4.The heaviest flexible appliances are placed first. Each is tried at every allowed start time within the shifting limit, and the start time with the best score is kept.
5.A few refinement passes then re-place each appliance to improve the result.
6.The score prefers, in this order: staying under the sanctioned load, a lower peak, and a smoother load across the day.

This is a simple greedy search, not a guaranteed best answer. It is fast and gives sensible schedules for a home.

###Getting started
