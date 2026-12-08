from datetime import datetime
import calendar
import math


# ==========================================
# AVAILABLE HOUSEHOLD APPLIANCES
# ==========================================

APPLIANCES = {

    "Light": 10,
    "Ceiling Fan": 50,
    "Air Conditioner": 1200,
    "Geyser": 2000,
    "Washing Machine": 550,
    "Table Fan": 30,
    "Computer": 100,
    "Laptop": 65,
    "Mobile Charger": 10,
    "Television": 80,
    "Refrigerator": 200,
    "Water Pump": 750,
    "Kitchen Chimney": 150,
    "Induction Cooktop": 2000,
    "Mixer Grinder": 500,
    "Electric Heater": 1500

}


# ==========================================
# FUNCTION: CALCULATE ENERGY
# ==========================================

def calculate_energy(power_watts, hours_per_day, days):

    daily_energy = (power_watts * hours_per_day) / 1000
    monthly_energy = daily_energy * days

    return daily_energy, monthly_energy


# ==========================================
# FUNCTION: CALCULATE ENERGY CHARGE
# ==========================================

def calculate_bill(units, slabs):

    remaining_units = units
    previous_limit = 0
    bill = 0

    for upper_limit, rate in slabs:

        if remaining_units <= 0:
            break

        slab_size = upper_limit - previous_limit

        units_in_slab = min(
            remaining_units,
            slab_size
        )

        bill = bill + (units_in_slab * rate)

        remaining_units = remaining_units - units_in_slab

        previous_limit = upper_limit

    return bill


# ==========================================
# FUNCTION: TIME CONVERSION
# ==========================================

SLOTS_PER_HOUR = 4
TOTAL_SLOTS = 24 * SLOTS_PER_HOUR
SLOT_MINUTES = 15


def time_to_slot(time_text):

    try:

        hour, minute = map(int, time_text.split(":"))

        if not (0 <= hour < 24 and 0 <= minute < 60):
            return None

        if minute % 15 != 0:
            return None

        return hour * SLOTS_PER_HOUR + minute // SLOT_MINUTES

    except ValueError:

        return None


def slot_to_time(slot):

    slot = slot % TOTAL_SLOTS

    hour = slot // SLOTS_PER_HOUR

    minute = (slot % SLOTS_PER_HOUR) * SLOT_MINUTES

    return f"{hour:02d}:{minute:02d}"


# ==========================================
# FUNCTION: LOAD CALCULATION
# ==========================================

def create_empty_load():

    return [0] * TOTAL_SLOTS


def add_appliance_load(load, appliance, start):

    duration = math.ceil(
        appliance[3] * SLOTS_PER_HOUR
    )

    power = appliance[2]

    for i in range(duration):

        slot = (start + i) % TOTAL_SLOTS

        load[slot] += power


# ==========================================
# FUNCTION: CALCULATE LOAD SCORE
# ==========================================

def calculate_score(load):

    peak_load = max(load)

    squared_load = sum(
        value ** 2 for value in load
    )

    return peak_load, squared_load


# ==========================================
# FUNCTION: OPTIMIZE APPLIANCE SCHEDULE
# ==========================================

def optimize_schedule(appliances):

    optimized_load = create_empty_load()

    schedule = {}

    # Essential appliances are scheduled first

    for i, appliance in enumerate(appliances):

        if appliance[1] == "3":

            start = appliance[4]

            schedule[i] = start

            add_appliance_load(
                optimized_load,
                appliance,
                start
            )

    # Flexible appliances

    flexible = [

        (i, appliance)

        for i, appliance in enumerate(appliances)

        if appliance[1] in ("1", "2")

    ]

    # Sort appliances according to energy requirement

    flexible.sort(
        key=lambda item: (
            item[1][2] * item[1][3]
        ),
        reverse=True
    )

    # Find the best operating time

    for index, appliance in flexible:

        duration = math.ceil(
            appliance[3] * SLOTS_PER_HOUR
        )

        best_start = None
        best_score = None

        for start in range(TOTAL_SLOTS):

            trial_load = optimized_load.copy()

            add_appliance_load(
                trial_load,
                appliance,
                start
            )

            score = calculate_score(
                trial_load
            )

            if best_score is None or score < best_score:

                best_score = score
                best_start = start

        if best_start is not None:

            schedule[index] = best_start

            add_appliance_load(
                optimized_load,
                appliance,
                best_start
            )

    return optimized_load, schedule


# ==========================================
# DATE AND BILLING PERIOD
# ==========================================

today = datetime.now()

print("Calculation date:", today.strftime("%d %B %Y"))

month = int(input("Enter billing month (1-12): "))
year = int(input("Enter billing year: "))

if month < 1 or month > 12:

    print("Invalid month.")
    exit()

if year < 1:

    print("Invalid year.")
    exit()

month_name = calendar.month_name[month]

days = calendar.monthrange(year, month)[1]

print()
print("Billing period:", month_name, year)
print("Days in month:", days)


# ==========================================
# WBSEDCL CONSUMER TYPE
# ==========================================

print("\n----- WBSEDCL CONSUMER TYPE -----")

print("1. Domestic Urban")
print("2. Domestic Rural")

consumer_type = input(
    "Enter consumer type (1/2): "
)


# ==========================================
# SANCTIONED LOAD
# ==========================================

sanctioned_load = float(
    input("\nEnter sanctioned load (kVA): ")
)

if sanctioned_load <= 0:

    print("Sanctioned load must be greater than zero.")
    exit()


# ==========================================
# WBSEDCL 2025-26 TARIFF
# ==========================================

urban_slabs = [

    (102, 5.04),

    (180, 6.33),

    (300, 7.12),

    (600, 7.52),

    (900, 7.69),

    (float("inf"), 9.22)

]


rural_slabs = [

    (102, 5.00),

    (180, 6.24),

    (300, 6.89),

    (600, 7.44),

    (900, 7.61),

    (float("inf"), 9.22)

]


# ==========================================
# SELECT TARIFF
# ==========================================

if consumer_type == "1":

    slabs = urban_slabs
    consumer_name = "Domestic Urban"


elif consumer_type == "2":

    slabs = rural_slabs
    consumer_name = "Domestic Rural"


else:

    print("Invalid consumer type.")
    exit()


# ==========================================
# ADD APPLIANCES
# ==========================================

appliances = []

number = int(
    input("\nHow many appliances do you want to add? ")
)


for i in range(number):

    print("\n==========================================")
    print("APPLIANCE", i + 1)
    print("==========================================")


    # ======================================
    # SELECT APPLIANCE
    # ======================================

    print("\n----- AVAILABLE APPLIANCES -----")

    appliance_list = list(APPLIANCES.items())

    for j, (name, power) in enumerate(appliance_list):

        print(
            j + 1,
            ".",
            name,
            "-",
            power,
            "W"
        )

    print("17. Add Custom Appliance")


    choice = int(
        input("\nChoose appliance number: ")
    )


    if choice == 17:

        name = input("Enter appliance name: ")

        power_watts = float(
            input("Enter power in Watts: ")
        )


    elif 1 <= choice <= len(appliance_list):

        name, power_watts = appliance_list[choice - 1]

        print("\nSelected appliance:", name)

        print("Power rating:", power_watts, "W")


    else:

        print("Invalid appliance choice.")
        exit()


    if power_watts <= 0:

        print("Power must be greater than zero.")
        exit()


    # ======================================
    # APPLIANCE TYPE
    # ======================================

    print("\nAppliance type:")

    print("1. Adjustable-duration")

    print("2. Cycle-based")

    print("3. Essential/continuous")


    appliance_type = input(
        "Enter appliance type (1/2/3): "
    )


    if appliance_type not in ("1", "2", "3"):

        print("Invalid appliance type.")
        exit()


    # ======================================
    # APPLIANCE QUANTITY
    # ======================================

    quantity = int(
        input("Enter quantity: ")
    )


    if quantity <= 0:

        print("Quantity must be greater than zero.")
        exit()


    # ======================================
    # USAGE DURATION
    # ======================================

    usage = float(
        input("Enter usage time: ")
    )


    print("\nTime unit:")

    print("1. Hours per day")

    print("2. Hours per week")


    time_unit = input(
        "Choose 1 or 2: "
    )


    if time_unit == "1":

        hours_per_day = usage


    elif time_unit == "2":

        hours_per_day = usage / 7


    else:

        print("Invalid time unit.")
        exit()


    if usage < 0 or hours_per_day > 24:

        print("Usage must be between 0 and 24 hours per day.")
        exit()


    # ======================================
    # ORIGINAL STARTING TIME
    # ======================================

    while True:

        start_time = input(
            "Enter current start time (HH:MM): "
        )

        original_start = time_to_slot(start_time)

        if original_start is not None:
            break

        print("Invalid time. Use 15-minute intervals.")


    # ======================================
    # STORE APPLIANCE
    # ======================================

    appliance = (

        name,
        appliance_type,
        power_watts * quantity,
        hours_per_day,
        original_start

    )

    appliances.append(appliance)


# ==========================================
# CALCULATE HOUSEHOLD CONSUMPTION
# ==========================================

total_daily_energy = 0

total_monthly_energy = 0


print("\n==========================================")
print("           APPLIANCE ANALYSIS")
print("==========================================")


for appliance in appliances:

    name = appliance[0]

    appliance_type = appliance[1]

    power_watts = appliance[2]

    hours_per_day = appliance[3]


    daily_energy, monthly_energy = calculate_energy(

        power_watts,
        hours_per_day,
        days

    )


    print(
        name,
        "→",
        round(daily_energy, 3),
        "kWh/day |",
        round(monthly_energy, 2),
        "kWh/month"
    )


    total_daily_energy += daily_energy

    total_monthly_energy += monthly_energy


# ==========================================
# CALCULATE ORIGINAL LOAD
# ==========================================

original_load = create_empty_load()


for appliance in appliances:

    add_appliance_load(

        original_load,
        appliance,
        appliance[4]

    )


# ==========================================
# OPTIMIZE HOUSEHOLD LOAD
# ==========================================

optimized_load, schedule = optimize_schedule(
    appliances
)


# ==========================================
# DISPLAY OPTIMIZED APPLIANCE TIMETABLE
# ==========================================

print("\n==========================================")
print("       OPTIMIZED APPLIANCE TIMETABLE")
print("==========================================")


print(
    f"{'APPLIANCE':<22}"
    f"{'ORIGINAL':<15}"
    f"{'OPTIMIZED':<15}"
)

print("-" * 52)


for i, appliance in enumerate(appliances):

    print(

        f"{appliance[0]:<22}"
        f"{slot_to_time(appliance[4]):<15}"
        f"{slot_to_time(schedule[i]):<15}"

    )


# ==========================================
# DISPLAY ORIGINAL LOAD
# ==========================================

print("\n==========================================")
print("       ORIGINAL DAILY LOAD PROFILE")
print("==========================================")


print(
    f"{'TIME':<20}"
    f"{'LOAD (W)':>12}"
)

print("-" * 32)


for i in range(TOTAL_SLOTS):

    print(

        f"{slot_to_time(i):<20}"
        f"{original_load[i]:>12.2f}"

    )


# ==========================================
# DISPLAY OPTIMIZED LOAD
# ==========================================

print("\n==========================================")
print("       OPTIMIZED DAILY LOAD PROFILE")
print("==========================================")


print(
    f"{'TIME':<20}"
    f"{'LOAD (W)':>12}"
)

print("-" * 32)


for i in range(TOTAL_SLOTS):

    print(

        f"{slot_to_time(i):<20}"
        f"{optimized_load[i]:>12.2f}"

    )


# ==========================================
# CALCULATE ORIGINAL AND OPTIMIZED PEAK LOAD
# ==========================================

original_peak = max(original_load)

optimized_peak = max(optimized_load)


peak_reduction = original_peak - optimized_peak


if original_peak > 0:

    peak_percentage = (

        peak_reduction / original_peak

    ) * 100


else:

    peak_percentage = 0


# ==========================================
# CALCULATE ENERGY CHARGE
# ==========================================

energy_charge = calculate_bill(

    total_monthly_energy,
    slabs

)


# ==========================================
# CALCULATE FIXED CHARGE
# ==========================================

fixed_charge = sanctioned_load * 30


# ==========================================
# TOTAL ESTIMATED CHARGE
# ==========================================

total_estimated_charge = (

    energy_charge + fixed_charge

)


# ==========================================
# FINAL RESULT
# ==========================================

print("\n==========================================")
print("       HOUSEHOLD ELECTRICITY ANALYSIS")
print("==========================================")


print(
    "Calculation date:",
    today.strftime("%d %B %Y")
)


print(
    "Billing period:",
    month_name,
    year
)


print(
    "Days in month:",
    days
)


print(
    "Consumer type:",
    consumer_name
)


print(
    "Sanctioned load:",
    sanctioned_load,
    "kVA"
)


print("------------------------------------------")


print(
    "Total daily consumption:",
    round(total_daily_energy, 2),
    "kWh"
)


print(
    "Total monthly consumption:",
    round(total_monthly_energy, 2),
    "kWh"
)


print(
    "Total monthly consumption:",
    round(total_monthly_energy, 2),
    "units"
)


print("------------------------------------------")


print(
    "Original peak load:",
    round(original_peak, 2),
    "W"
)


print(
    "Optimized peak load:",
    round(optimized_peak, 2),
    "W"
)


print(
    "Peak load reduction:",
    round(peak_reduction, 2),
    "W"
)


print(
    "Peak reduction percentage:",
    round(peak_percentage, 2),
    "%"
)


print("------------------------------------------")


print(
    "Energy charge: ₹",
    round(energy_charge, 2)
)


print(
    "Fixed charge: ₹",
    round(fixed_charge, 2)
)


print(
    "Estimated total charge: ₹",
    round(total_estimated_charge, 2)
)


print("------------------------------------------")


print("IMPORTANT:")


print(
    "Multiple household appliances can be added and calculated."
)


print(
    "Flexible appliances are shifted to reduce overlapping loads."
)


print(
    "Essential appliances retain their original operating time."
)


print(
    "Cycle-based appliances are treated as continuous operating blocks."
)


print(
    "Optimization reduces simultaneous peak load."
)


print(
    "With a flat per-unit tariff, shifting usage does not reduce total energy charges."
)


print(
    "Actual bill savings depend on applicable tariff and other charges."
)


print(
    "This is a scheduling estimate and not a live appliance control system."
)


print("==========================================")
