# spheria_functions/health_functions.py

import pandas as pd

# Load the data

def load_health_data(data_path, start_date=None, end_date=None):
    """Load health data from the specified CSV file and filter by date range."""
    try:
        health_df = pd.read_csv(data_path, parse_dates=['Date'])
        if start_date:
            health_df = health_df[health_df['Date'] >= start_date]
        if end_date:
            health_df = health_df[health_df['Date'] <= end_date]
        return health_df
    except Exception as e:
        print(f"Error reading health data from {data_path}: {e}")
        return pd.DataFrame()  # Return empty DataFrame as fallback
    
###############################################################################################################

def calculate_current_weight(data_path, start_date=None, end_date=None):
    """Calculate the most recent weight from the data, skipping blank or NaN values."""
    health_df = load_health_data(data_path, start_date, end_date)
    if health_df.empty or 'Weight in KG' not in health_df.columns:
        return "No weight data available - Please notify the user that something went wrong with the function!"
    # Drop rows where 'Weight in KG' is NaN or blank
    health_df = health_df.dropna(subset=['Weight in KG'])
    if health_df.empty:
        return "No valid weight data available - Please notify the user that something went wrong with the function!"
    # Get the last non-NaN weight
    current_weight = health_df['Weight in KG'].iloc[-1]
    return f"Your current weight is {current_weight} kg."


def calculate_average_weight(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if health_df.empty or 'Weight in KG' not in health_df.columns:
        return "No weight data available - Please notify the user that something went wrong with the function!"
    avg_weight = round(health_df['Weight in KG'].mean(), 2)
    return f"Your average weight over the specified period is {avg_weight} kg."

def calculate_max_weight(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if health_df.empty or 'Weight in KG' not in health_df.columns:
        return "No weight data available - Please notify the user that something went wrong with the function!"
    max_weight = health_df['Weight in KG'].max()
    date = health_df.loc[health_df['Weight in KG'].idxmax(), 'Date'].strftime('%Y-%m-%d')
    return f"Your maximum recorded weight is {max_weight} kg on {date}."

def calculate_min_weight(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if health_df.empty or 'Weight in KG' not in health_df.columns:
        return "No weight data available - Please notify the user that something went wrong with the function!"
    min_weight = health_df['Weight in KG'].min()
    date = health_df.loc[health_df['Weight in KG'].idxmin(), 'Date'].strftime('%Y-%m-%d')
    return f"Your minimum recorded weight is {min_weight} kg on {date}."

def analyze_weight_trend(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if health_df.empty or 'Weight in KG' not in health_df.columns:
        return "No weight data available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['Weight in KG'].iloc[-1] > health_df['Weight in KG'].iloc[0] else \
            "decreasing" if health_df['Weight in KG'].iloc[-1] < health_df['Weight in KG'].iloc[0] else "stable"
    return f"Your weight trend over the specified period is {trend}."

def weight_change_since_last(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if health_df.empty or 'Weight in KG' not in health_df.columns or len(health_df) < 2:
        return "Not enough weight data to calculate change."
    latest_weight = health_df['Weight in KG'].iloc[-1]
    previous_weight = health_df['Weight in KG'].iloc[-2]
    change = latest_weight - previous_weight
    status = "increased" if change > 0 else "decreased" if change < 0 else "unchanged"
    return f"Your weight has {status} by {abs(change)} kg since the last measurement."

def calculate_average_bmi(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Body Mass Index' not in health_df.columns or health_df['Body Mass Index'].empty:
        return "No BMI data available - Please notify the user that something went wrong with the function!"
    avg_bmi = round(health_df['Body Mass Index'].mean(), 2)
    return f"Your average Body Mass Index (BMI) over the specified period is {avg_bmi}."

def calculate_max_bmi(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Body Mass Index' not in health_df.columns or health_df['Body Mass Index'].empty:
        return "No BMI data available - Please notify the user that something went wrong with the function!"
    max_bmi = health_df['Body Mass Index'].max()
    date = health_df.loc[health_df['Body Mass Index'].idxmax(), 'Date'].strftime('%Y-%m-%d')
    return f"Your maximum BMI is {max_bmi} on {date}."

def calculate_min_bmi(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Body Mass Index' not in health_df.columns or health_df['Body Mass Index'].empty:
        return "No BMI data available - Please notify the user that something went wrong with the function!"
    min_bmi = health_df['Body Mass Index'].min()
    date = health_df.loc[health_df['Body Mass Index'].idxmin(), 'Date'].strftime('%Y-%m-%d')
    return f"Your minimum BMI is {min_bmi} on {date}."

def calculate_average_fat_ratio(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Fat Ratio' not in health_df.columns or health_df['Fat Ratio'].empty:
        return "No Fat Ratio data available - Please notify the user that something went wrong with the function!"
    avg_fat_ratio = round(health_df['Fat Ratio'].mean(), 2)
    return f"Your average fat ratio over the specified period is {avg_fat_ratio}%."

def calculate_average_fat_free_mass(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Fat Free Mass in KG' not in health_df.columns or health_df['Fat Free Mass in KG'].empty:
        return "No Fat Free Mass data available - Please notify the user that something went wrong with the function!"
    avg_fat_free_mass = round(health_df['Fat Free Mass in KG'].mean(), 2)
    return f"Your average fat-free mass over the specified period is {avg_fat_free_mass} kg."

def calculate_average_fat_mass(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Fat Mass Weight in KG' not in health_df.columns or health_df['Fat Mass Weight in KG'].empty:
        return "No Fat Mass data available - Please notify the user that something went wrong with the function!"
    avg_fat_mass = round(health_df['Fat Mass Weight in KG'].mean(), 2)
    return f"Your average fat mass over the specified period is {avg_fat_mass} kg."

def calculate_total_steps_today(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Date' not in health_df.columns or 'Total Steps' not in health_df.columns:
        return "Steps data not available - Please notify the user that something went wrong with the function!"
    today = pd.to_datetime('today').normalize()
    today_steps = health_df[health_df['Date'] == today.strftime('%Y-%m-%d')]['Total Steps'].sum()
    return f"Your total steps today are {today_steps} steps."

def calculate_average_steps_per_day(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Total Steps' not in health_df.columns:
        return "Steps data not available - Please notify the user that something went wrong with the function!"
    avg_steps = int(health_df['Total Steps'].mean())
    return f"Your average steps per day over the specified period are {avg_steps} steps."

def calculate_total_distance(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Distance in Meters' not in health_df.columns:
        return "Distance data not available - Please notify the user that something went wrong with the function!"
    total_distance_km = round(health_df['Distance in Meters'].sum() / 1000, 2)
    return f"Your total distance covered over the specified period is {total_distance_km} kilometers."

def calculate_average_distance_per_activity(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Distance in Meters' not in health_df.columns or 'Activity' not in health_df.columns:
        return "Distance or Activity data not available - Please notify the user that something went wrong with the function!"
    avg_distance = health_df.groupby('Activity')['Distance in Meters'].mean().round(2)
    response = "Average distance per activity over the specified period:\n"
    for activity, distance in avg_distance.items():
        response += f"- {activity}: {distance / 1000} km\n"
    return response.strip()

def calculate_total_calories_burned(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Calories Burned' not in health_df.columns:
        return "Calories Burned data not available - Please notify the user that something went wrong with the function!"
    total_calories = health_df['Calories Burned'].sum()
    return f"Your total calories burned from activities over the specified period are {total_calories} kcal."

def calculate_average_calories_per_activity(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Calories Burned' not in health_df.columns or 'Activity' not in health_df.columns:
        return "Calories Burned or Activity data not available - Please notify the user that something went wrong with the function!"
    avg_calories = health_df.groupby('Activity')['Calories Burned'].mean().round(2)
    response = "Average calories burned per activity over the specified period:\n"
    for activity, calories in avg_calories.items():
        response += f"- {activity}: {calories} kcal\n"
    return response.strip()

def calculate_most_frequent_activity(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Activity' not in health_df.columns:
        return "Activity data not available - Please notify the user that something went wrong with the function!"
    most_freq_activity = health_df['Activity'].mode()
    if most_freq_activity.empty:
        return "No activity data available - Please notify the user that something went wrong with the function!"
    activity = most_freq_activity.iloc[0]
    count = (health_df['Activity'] == activity).sum()
    return f"Your most frequent activity over the specified period is '{activity}' with {count} occurrences."

def activity_duration_statistics(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Duration' not in health_df.columns:
        return "Duration data not available - Please notify the user that something went wrong with the function!"
    avg_duration = health_df['Duration'].mean()
    max_duration = health_df['Duration'].max()
    min_duration = health_df['Duration'].min()
    return (f"Activity Duration Statistics over the specified period:\n"
            f"- Average Duration: {round(avg_duration, 2)} minutes\n"
            f"- Maximum Duration: {max_duration} minutes\n"
            f"- Minimum Duration: {min_duration} minutes")

def count_active_days(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Date' not in health_df.columns or 'Total Steps' not in health_df.columns:
        return "Steps or Date data not available - Please notify the user that something went wrong with the function!"
    active_days = health_df[health_df['Total Steps'] > 0]['Date'].dt.date.nunique()
    return f"You have been active on {active_days} days over the specified period."

def longest_activity_duration(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Duration' not in health_df.columns or 'Activity' not in health_df.columns or 'Date' not in health_df.columns:
        return "Duration, Activity, or Date data not available - Please notify the user that something went wrong with the function!"
    max_duration = health_df['Duration'].max()
    activity = health_df.loc[health_df['Duration'].idxmax(), 'Activity']
    date = health_df.loc[health_df['Duration'].idxmax(), 'Date'].strftime('%Y-%m-%d')
    return f"Your longest activity over the specified period was '{activity}' lasting {max_duration} minutes on {date}."

def calculate_current_avg_heart_rate(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Average Heart Rate' not in health_df.columns or health_df['Average Heart Rate'].empty:
        return "Average Heart Rate data not available - Please notify the user that something went wrong with the function!"
    current_hr = health_df['Average Heart Rate'].iloc[-1]
    return f"Your current average heart rate is {current_hr} bpm."

def calculate_average_heart_rate(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Average Heart Rate' not in health_df.columns:
        return "Average Heart Rate data not available - Please notify the user that something went wrong with the function!"
    avg_hr = round(health_df['Average Heart Rate'].mean(), 2)
    return f"Your average heart rate over the specified period is {avg_hr} bpm."

def calculate_max_heart_rate(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Maximum Heart Rate' not in health_df.columns or health_df['Maximum Heart Rate'].empty:
        return "Maximum Heart Rate data not available - Please notify the user that something went wrong with the function!"
    max_hr = health_df['Maximum Heart Rate'].max()
    date = health_df.loc[health_df['Maximum Heart Rate'].idxmax(), 'Date'].strftime('%Y-%m-%d')
    return f"Your maximum heart rate over the specified period is {max_hr} bpm on {date}."

def analyze_heart_rate_trend(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Average Heart Rate' not in health_df.columns or 'Date' not in health_df.columns:
        return "Heart Rate or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['Average Heart Rate'].iloc[-1] > health_df['Average Heart Rate'].iloc[0] else \
            "decreasing" if health_df['Average Heart Rate'].iloc[-1] < health_df['Average Heart Rate'].iloc[0] else "stable"
    return f"Your average heart rate trend over the specified period is {trend}."

def latest_ecg_heart_rate(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Average Heart Rate (ECG)' not in health_df.columns or health_df['Average Heart Rate (ECG)'].empty:
        return "ECG Heart Rate data not available - Please notify the user that something went wrong with the function!"
    latest_ecg_hr = health_df['Average Heart Rate (ECG)'].iloc[-1]
    return f"Your latest ECG measured average heart rate is {latest_ecg_hr} bpm."

def calculate_average_diastolic(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Diastolic' not in health_df.columns or health_df['Diastolic'].empty:
        return "Diastolic blood pressure data not available - Please notify the user that something went wrong with the function!"
    avg_diastolic = round(health_df['Diastolic'].mean(), 2)
    return f"Your average diastolic blood pressure over the specified period is {avg_diastolic} mmHg."

def calculate_average_systolic(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Systolic' not in health_df.columns or health_df['Systolic'].empty:
        return "Systolic blood pressure data not available - Please notify the user that something went wrong with the function!"
    avg_systolic = round(health_df['Systolic'].mean(), 2)
    return f"Your average systolic blood pressure over the specified period is {avg_systolic} mmHg."

def calculate_current_blood_pressure(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Systolic' not in health_df.columns or 'Diastolic' not in health_df.columns or health_df.empty:
        return "Blood pressure data not available - Please notify the user that something went wrong with the function!"
    latest_systolic = health_df['Systolic'].iloc[-1]
    latest_diastolic = health_df['Diastolic'].iloc[-1]
    return f"Your current blood pressure is {latest_systolic}/{latest_diastolic} mmHg."

def calculate_max_systolic(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Systolic' not in health_df.columns or health_df['Systolic'].empty:
        return "Systolic blood pressure data not available - Please notify the user that something went wrong with the function!"
    max_systolic = health_df['Systolic'].max()
    date = health_df.loc[health_df['Systolic'].idxmax(), 'Date'].strftime('%Y-%m-%d')
    return f"Your maximum systolic blood pressure over the specified period is {max_systolic} mmHg on {date}."

def calculate_min_systolic(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Systolic' not in health_df.columns or health_df['Systolic'].empty:
        return "Systolic blood pressure data not available - Please notify the user that something went wrong with the function!"
    min_systolic = health_df['Systolic'].min()
    date = health_df.loc[health_df['Systolic'].idxmin(), 'Date'].strftime('%Y-%m-%d')
    return f"Your minimum systolic blood pressure over the specified period is {min_systolic} mmHg on {date}."

def analyze_blood_pressure_trend(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Systolic' not in health_df.columns or 'Diastolic' not in health_df.columns or 'Date' not in health_df.columns:
        return "Blood Pressure or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend_sys = "increasing" if health_df['Systolic'].iloc[-1] > health_df['Systolic'].iloc[0] else \
                "decreasing" if health_df['Systolic'].iloc[-1] < health_df['Systolic'].iloc[0] else "stable"
    trend_dia = "increasing" if health_df['Diastolic'].iloc[-1] > health_df['Diastolic'].iloc[0] else \
                "decreasing" if health_df['Diastolic'].iloc[-1] < health_df['Diastolic'].iloc[0] else "stable"
    return f"Your systolic blood pressure trend over the specified period is {trend_sys} and diastolic trend is {trend_dia}."

def calculate_average_spo2(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'SpO2' not in health_df.columns or health_df['SpO2'].empty:
        return "SpO2 data not available - Please notify the user that something went wrong with the function!"
    avg_spo2 = round(health_df['SpO2'].mean(), 2)
    return f"Your average SpO2 level over the specified period is {avg_spo2}%."

def calculate_current_spo2(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'SpO2' not in health_df.columns or health_df['SpO2'].empty:
        return "SpO2 data not available - Please notify the user that something went wrong with the function!"
    current_spo2 = health_df['SpO2'].iloc[-1]
    return f"Your current SpO2 level is {current_spo2}%."

def calculate_average_pulse(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Pulse' not in health_df.columns or health_df['Pulse'].empty:
        return "Pulse data not available - Please notify the user that something went wrong with the function!"
    avg_pulse = round(health_df['Pulse'].mean(), 2)
    return f"Your average pulse rate over the specified period is {avg_pulse} bpm."

def analyze_spo2_trend(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'SpO2' not in health_df.columns or 'Date' not in health_df.columns:
        return "SpO2 or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['SpO2'].iloc[-1] > health_df['SpO2'].iloc[0] else \
            "decreasing" if health_df['SpO2'].iloc[-1] < health_df['SpO2'].iloc[0] else "stable"
    return f"Your SpO2 trend over the specified period is {trend}."

def calculate_total_minutes_slept(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Minutes Sleeping' not in health_df.columns or health_df['Minutes Sleeping'].empty:
        return "Minutes Sleeping data not available - Please notify the user that something went wrong with the function!"
    total_minutes = health_df['Minutes Sleeping'].sum()
    return f"You have slept a total of {total_minutes} minutes over the specified period."

def calculate_average_hours_of_sleep(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Hours of Sleep' not in health_df.columns or health_df['Hours of Sleep'].empty:
        return "Hours of Sleep data not available - Please notify the user that something went wrong with the function!"
    avg_hours = round(health_df['Hours of Sleep'].mean(), 2)
    return f"Your average hours of sleep per night over the specified period are {avg_hours} hours."

def calculate_average_light_sleep(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Minutes in L0 Sleep (Light)' not in health_df.columns or health_df['Minutes in L0 Sleep (Light)'].empty:
        return "Light Sleep data not available - Please notify the user that something went wrong with the function!"
    avg_light = round(health_df['Minutes in L0 Sleep (Light)'].mean(), 2)
    return f"Your average minutes in light sleep per night over the specified period are {avg_light} minutes."

def calculate_average_deep_sleep(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Minutes in L3 Sleep (Deep)' not in health_df.columns or health_df['Minutes in L3 Sleep (Deep)'].empty:
        return "Deep Sleep data not available - Please notify the user that something went wrong with the function!"
    avg_deep = round(health_df['Minutes in L3 Sleep (Deep)'].mean(), 2)
    return f"Your average minutes in deep sleep per night over the specified period are {avg_deep} minutes."

def calculate_average_rem_sleep(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Minutes in REM Sleep' not in health_df.columns or health_df['Minutes in REM Sleep'].empty:
        return "REM Sleep data not available - Please notify the user that something went wrong with the function!"
    avg_rem = round(health_df['Minutes in REM Sleep'].mean(), 2)
    return f"Your average minutes in REM sleep per night over the specified period are {avg_rem} minutes."

def calculate_sleep_efficiency(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Minutes Sleeping' not in health_df.columns or 'Minutes Awake' not in health_df.columns:
        return "Sleep or Awake time data not available - Please notify the user that something went wrong with the function!"
    total_sleep = health_df['Minutes Sleeping'] + health_df['Minutes Awake']
    sleep_efficiency = (health_df['Minutes Sleeping'] / total_sleep) * 100
    avg_efficiency = round(sleep_efficiency.mean(), 2)
    return f"Your average sleep efficiency over the specified period is {avg_efficiency}%."

def analyze_sleep_trend(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Hours of Sleep' not in health_df.columns or 'Date' not in health_df.columns:
        return "Sleep or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['Hours of Sleep'].iloc[-1] > health_df['Hours of Sleep'].iloc[0] else \
            "decreasing" if health_df['Hours of Sleep'].iloc[-1] < health_df['Hours of Sleep'].iloc[0] else "stable"
    return f"Your sleep hours trend over the specified period is {trend}."

def calculate_average_bed_time(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Bed Time in HH:MM format' not in health_df.columns or health_df['Bed Time in HH:MM format'].empty:
        return "Bed Time data not available - Please notify the user that something went wrong with the function!"
    bed_times = pd.to_datetime(health_df['Bed Time in HH:MM format'], format='%H:%M', errors='coerce').dropna()
    if bed_times.empty:
        return "No valid Bed Time data available - Please notify the user that something went wrong with the function!"
    avg_bed_time_seconds = bed_times.dt.hour * 3600 + bed_times.dt.minute * 60
    avg_seconds = avg_bed_time_seconds.mean()
    avg_time = pd.to_datetime(avg_seconds, unit='s').time()
    return f"Your average bed time over the specified period is {avg_time.strftime('%H:%M')}."

def calculate_average_awake_time(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Awake Time in HH:MM format' not in health_df.columns or health_df['Awake Time in HH:MM format'].empty:
        return "Awake Time data not available - Please notify the user that something went wrong with the function!"
    awake_times = pd.to_datetime(health_df['Awake Time in HH:MM format'], format='%H:%M', errors='coerce').dropna()
    if awake_times.empty:
        return "No valid Awake Time data available - Please notify the user that something went wrong with the function!"
    avg_awake_seconds = awake_times.dt.hour * 3600 + awake_times.dt.minute * 60
    avg_seconds = avg_awake_seconds.mean()
    avg_time = pd.to_datetime(avg_seconds, unit='s').time()
    return f"Your average awake time over the specified period is {avg_time.strftime('%H:%M')}."

def calculate_total_cpap_compliance_time(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'CPAP Compliance Time' not in health_df.columns or health_df['CPAP Compliance Time'].empty:
        return "CPAP Compliance Time data not available - Please notify the user that something went wrong with the function!"
    total_compliance = health_df['CPAP Compliance Time'].sum()
    return f"Your total CPAP compliance time over the specified period is {total_compliance} minutes."

def calculate_average_cpap_compliance_time(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'CPAP Compliance Time' not in health_df.columns or health_df['CPAP Compliance Time'].empty:
        return "CPAP Compliance Time data not available - Please notify the user that something went wrong with the function!"
    avg_compliance = round(health_df['CPAP Compliance Time'].mean(), 2)
    return f"Your average CPAP compliance time over the specified period is {avg_compliance} minutes per session."

def calculate_average_p95(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'P95' not in health_df.columns or health_df['P95'].empty:
        return "P95 data not available - Please notify the user that something went wrong with the function!"
    avg_p95 = round(health_df['P95'].mean(), 2)
    return f"Your average P95 over the specified period is {avg_p95} cm H₂O."

def calculate_average_mean_pressure(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Mean Pressure' not in health_df.columns or health_df['Mean Pressure'].empty:
        return "Mean Pressure data not available - Please notify the user that something went wrong with the function!"
    avg_mean_pressure = round(health_df['Mean Pressure'].mean(), 2)
    return f"Your average mean pressure over the specified period is {avg_mean_pressure} cm H₂O."

def calculate_average_ai(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'AI' not in health_df.columns or health_df['AI'].empty:
        return "AI data not available - Please notify the user that something went wrong with the function!"
    avg_ai = round(health_df['AI'].mean(), 2)
    return f"Your average AI (Apnea Index) over the specified period is {avg_ai} events/hour."

def calculate_average_hi(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'HI' not in health_df.columns or health_df['HI'].empty:
        return "HI data not available - Please notify the user that something went wrong with the function!"
    avg_hi = round(health_df['HI'].mean(), 2)
    return f"Your average HI (Hypopnea Index) over the specified period is {avg_hi} events/hour."

def calculate_average_cai(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'CAI' not in health_df.columns or health_df['CAI'].empty:
        return "CAI data not available - Please notify the user that something went wrong with the function!"
    avg_cai = round(health_df['CAI'].mean(), 2)
    return f"Your average CAI (Central Apnea Index) over the specified period is {avg_cai} events/hour."

def calculate_total_high_leak_time(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'High Leak Time' not in health_df.columns or health_df['High Leak Time'].empty:
        return "High Leak Time data not available - Please notify the user that something went wrong with the function!"
    total_high_leak = health_df['High Leak Time'].sum()
    return f"Your total high leak time over the specified period is {total_high_leak} minutes."

def analyze_cpap_compliance_trend(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'CPAP Compliance Time' not in health_df.columns or 'Date' not in health_df.columns or health_df.empty:
        return "CPAP Compliance Time or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['CPAP Compliance Time'].iloc[-1] > health_df['CPAP Compliance Time'].iloc[0] else \
            "decreasing" if health_df['CPAP Compliance Time'].iloc[-1] < health_df['CPAP Compliance Time'].iloc[0] else "stable"
    return f"Your CPAP compliance trend over the specified period is {trend}."

def calculate_total_standing_duration(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Standing Duration' not in health_df.columns or health_df['Standing Duration'].empty:
        return "Standing Duration data not available - Please notify the user that something went wrong with the function!"
    total_standing = health_df['Standing Duration'].sum()
    return f"Your total standing duration over the specified period is {total_standing} minutes."

def calculate_average_standing_duration(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Standing Duration' not in health_df.columns or health_df['Standing Duration'].empty:
        return "Standing Duration data not available - Please notify the user that something went wrong with the function!"
    avg_standing = round(health_df['Standing Duration'].mean(), 2)
    return f"Your average standing duration over the specified period is {avg_standing} minutes per day."

def analyze_standing_duration_trend(data_path, start_date=None, end_date=None):
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Standing Duration' not in health_df.columns or 'Date' not in health_df.columns or health_df.empty:
        return "Standing Duration or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['Standing Duration'].iloc[-1] > health_df['Standing Duration'].iloc[0] else \
            "decreasing" if health_df['Standing Duration'].iloc[-1] < health_df['Standing Duration'].iloc[0] else "stable"
    return f"Your standing duration trend over the specified period is {trend}."


def nutrition_trend(data_path, start_date=None, end_date=None):
    """Analyze the trend of nutritional intake over the specified period."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Total Calories Consumed' not in health_df.columns or 'Date' not in health_df.columns:
        return "Nutritional data or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['Total Calories Consumed'].iloc[-1] > health_df['Total Calories Consumed'].iloc[0] else \
            "decreasing" if health_df['Total Calories Consumed'].iloc[-1] < health_df['Total Calories Consumed'].iloc[0] else "stable"
    return f"Your nutritional intake trend over the specified period is {trend}."

def overall_health_summary(data_path, start_date=None, end_date=None):
    """Provide an overall health summary based on various metrics."""
    health_df = load_health_data(data_path, start_date, end_date)
    if health_df.empty:
        return "No health data available for the specified period."
    
    summary = []
    
    # Weight Summary
    if 'Weight in KG' in health_df.columns:
        current_weight = health_df['Weight in KG'].iloc[-1]
        avg_weight = round(health_df['Weight in KG'].mean(), 2)
        summary.append(f"Current Weight: {current_weight} kg")
        summary.append(f"Average Weight: {avg_weight} kg")
    
    # BMI Summary
    if 'Body Mass Index' in health_df.columns:
        current_bmi = health_df['Body Mass Index'].iloc[-1]
        avg_bmi = round(health_df['Body Mass Index'].mean(), 2)
        summary.append(f"Current BMI: {current_bmi}")
        summary.append(f"Average BMI: {avg_bmi}")
    
    # Heart Rate Summary
    if 'Average Heart Rate' in health_df.columns:
        current_hr = health_df['Average Heart Rate'].iloc[-1]
        avg_hr = round(health_df['Average Heart Rate'].mean(), 2)
        summary.append(f"Current Average Heart Rate: {current_hr} bpm")
        summary.append(f"Average Heart Rate: {avg_hr} bpm")
    
    # Blood Pressure Summary
    if 'Systolic' in health_df.columns and 'Diastolic' in health_df.columns:
        latest_systolic = health_df['Systolic'].iloc[-1]
        latest_diastolic = health_df['Diastolic'].iloc[-1]
        summary.append(f"Current Blood Pressure: {latest_systolic}/{latest_diastolic} mmHg")
    
    # Sleep Summary
    if 'Hours of Sleep' in health_df.columns:
        avg_sleep = round(health_df['Hours of Sleep'].mean(), 2)
        summary.append(f"Average Hours of Sleep: {avg_sleep} hours/night")
    
    # Activity Summary
    if 'Total Steps' in health_df.columns:
        total_steps = health_df['Total Steps'].sum()
        avg_steps = int(health_df['Total Steps'].mean())
        summary.append(f"Total Steps: {total_steps} steps")
        summary.append(f"Average Steps per Day: {avg_steps} steps/day")
    
    # Combine all summaries
    if summary:
        return "Overall Health Summary:\n" + "\n".join(summary)
    else:
        return "No sufficient health data available to generate a summary."

def latest_symptoms(data_path, start_date=None, end_date=None):
    """Retrieve the latest reported symptoms."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Symptoms' not in health_df.columns or health_df['Symptoms'].empty:
        return "No symptoms data available - Please notify the user that something went wrong with the function!"
    latest_symptom = health_df['Symptoms'].iloc[-1]
    date = health_df['Date'].iloc[-1].strftime('%Y-%m-%d')
    return f"Latest reported symptoms on {date}: {latest_symptom}."

def bmi_classification(data_path, start_date=None, end_date=None):
    """Classify BMI based on the latest BMI value."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Body Mass Index' not in health_df.columns or health_df['Body Mass Index'].empty:
        return "BMI data not available - Please notify the user that something went wrong with the function!"
    latest_bmi = health_df['Body Mass Index'].iloc[-1]
    if latest_bmi < 18.5:
        classification = "Underweight"
    elif 18.5 <= latest_bmi < 24.9:
        classification = "Normal weight"
    elif 25 <= latest_bmi < 29.9:
        classification = "Overweight"
    else:
        classification = "Obesity"
    return f"Your latest BMI is {latest_bmi}, which is classified as {classification}."

def steps_per_day(data_path, start_date=None, end_date=None):
    """Retrieve total steps per day."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Date' not in health_df.columns or 'Total Steps' not in health_df.columns:
        return "Steps data not available - Please notify the user that something went wrong with the function!"
    steps_daily = health_df.groupby(health_df['Date'].dt.date)['Total Steps'].sum()
    response = "Total Steps per Day:\n"
    for date, steps in steps_daily.items():
        response += f"- {date}: {steps} steps\n"
    return response.strip()

def distance_per_day(data_path, start_date=None, end_date=None):
    """Retrieve total distance covered per day."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Date' not in health_df.columns or 'Distance in Meters' not in health_df.columns:
        return "Distance data not available - Please notify the user that something went wrong with the function!"
    distance_daily = health_df.groupby(health_df['Date'].dt.date)['Distance in Meters'].sum().round(2) / 1000
    response = "Total Distance Covered per Day:\n"
    for date, distance in distance_daily.items():
        response += f"- {date}: {distance} km\n"
    return response.strip()

def active_minutes_per_day(data_path, start_date=None, end_date=None):
    """Retrieve active minutes per day."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Date' not in health_df.columns or 'Active Minutes' not in health_df.columns:
        return "Active minutes data not available - Please notify the user that something went wrong with the function!"
    active_minutes_daily = health_df.groupby(health_df['Date'].dt.date)['Active Minutes'].sum().round(2)
    response = "Active Minutes per Day:\n"
    for date, minutes in active_minutes_daily.items():
        response += f"- {date}: {minutes} minutes\n"
    return response.strip()

def steps_trend(data_path, start_date=None, end_date=None):
    """Analyze the trend of steps over the specified period."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Total Steps' not in health_df.columns or 'Date' not in health_df.columns:
        return "Steps or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['Total Steps'].iloc[-1] > health_df['Total Steps'].iloc[0] else \
            "decreasing" if health_df['Total Steps'].iloc[-1] < health_df['Total Steps'].iloc[0] else "stable"
    return f"Your steps trend over the specified period is {trend}."

def distance_trend(data_path, start_date=None, end_date=None):
    """Analyze the trend of distance covered over the specified period."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Distance in Meters' not in health_df.columns or 'Date' not in health_df.columns:
        return "Distance or Date data not available - Please notify the user that something went wrong with the function!"
    health_df = health_df.sort_values('Date')
    trend = "increasing" if health_df['Distance in Meters'].iloc[-1] > health_df['Distance in Meters'].iloc[0] else \
            "decreasing" if health_df['Distance in Meters'].iloc[-1] < health_df['Distance in Meters'].iloc[0] else "stable"
    return f"Your distance trend over the specified period is {trend}."

def total_sleep_cycles(data_path, start_date=None, end_date=None):
    """Calculate total sleep cycles over the specified period."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Sleep Cycles' not in health_df.columns:
        return "Sleep cycles data not available - Please notify the user that something went wrong with the function!"
    total_cycles = health_df['Sleep Cycles'].sum()
    return f"You have completed a total of {total_cycles} sleep cycles over the specified period."

def average_sleep_cycles_per_night(data_path, start_date=None, end_date=None):
    """Calculate average sleep cycles per night."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Sleep Cycles' not in health_df.columns or 'Date' not in health_df.columns:
        return "Sleep cycles or Date data not available - Please notify the user that something went wrong with the function!"
    avg_cycles = round(health_df.groupby(health_df['Date'].dt.date)['Sleep Cycles'].mean().mean(), 2)
    return f"Your average sleep cycles per night over the specified period are {avg_cycles} cycles."

def average_sleep_awake_minutes(data_path, start_date=None, end_date=None):
    """Calculate average awake minutes during sleep."""
    health_df = load_health_data(data_path, start_date, end_date)
    if 'Awake Minutes During Sleep' not in health_df.columns:
        return "Awake minutes during sleep data not available - Please notify the user that something went wrong with the function!"
    avg_awake_minutes = round(health_df['Awake Minutes During Sleep'].mean(), 2)
    return f"Your average awake minutes during sleep over the specified period are {avg_awake_minutes} minutes."


if __name__ == "__main__":
    # Set the path to your data file
    Health_Data = r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\data_processing\Inspect\health_data.csv"

    
    # Example of running the function
    # You can specify start_date and end_date if needed
    current_weight_message = calculate_current_weight(Health_Data)
    
    # Print the result
    print(current_weight_message)