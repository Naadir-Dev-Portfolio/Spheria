# spheria_functions/finance_functions.py

import pandas as pd
from datetime import datetime
import numpy as np
import json

# Define paths to financial data
MAIN_FINANCE_DATA_PATH = r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\data_processing\Inspect\cleansed_financial_data.csv"
CREDIT_CARD_DATA_PATH = r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\data_processing\Inspect\cleansed_financial_cc_data.csv"
PORTFOLIO_VALUES_PATH = r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\visualization\portfolio_values.json"

def load_main_finance_data(data_path, start_date=None, end_date=None):
    """Load main finance data from the specified CSV file and filter by date range."""
    try:
        finance_df = pd.read_csv(data_path, parse_dates=['Date'])
        if start_date:
            finance_df = finance_df[finance_df['Date'] >= pd.to_datetime(start_date)]
        if end_date:
            finance_df = finance_df[finance_df['Date'] <= pd.to_datetime(end_date)]
        return finance_df
    except Exception as e:
        print(f"Error reading main finance data from {data_path}: {e}")
        return pd.DataFrame()

def load_portfolio_values(file_path):
    """Load portfolio values from a JSON file."""
    try:
        with open(file_path, 'r') as file:
            portfolio_values = json.load(file)
        return portfolio_values
    except Exception as e:
        print(f"Error reading portfolio values from {file_path}: {e}")
        return {}

##################################################################################################

# All functions are below

def load_credit_card_data(data_path, start_date=None, end_date=None):
    """Load credit card data from the specified CSV file and filter by date range."""
    try:
        cc_df = pd.read_csv(data_path, parse_dates=['Date'])
        if start_date:
            cc_df = cc_df[cc_df['Date'] >= pd.to_datetime(start_date)]
        if end_date:
            cc_df = cc_df[cc_df['Date'] <= pd.to_datetime(end_date)]
        return cc_df
    except Exception as e:
        print(f"Error reading credit card data from {data_path}: {e}")
        return pd.DataFrame()

###############################################################################################################
# Main Finance Data Functions

def calculate_total_expenses(data_path, start_date=None, end_date=None):
    """Calculate the total amount paid out within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "No paid out data available."
    total_paid_out = finance_df['Paid out'].sum()
    return f"Total paid out: ${total_paid_out:,.2f}"

def calculate_total_paid_in(data_path, start_date=None, end_date=None):
    """Calculate the total amount paid in within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid in' not in finance_df.columns:
        return "No paid in data available."
    total_paid_in = finance_df['Paid in'].sum()
    return f"Total paid in: ${total_paid_in:,.2f}"

def calculate_net_balance(data_path, start_date=None, end_date=None):
    """Calculate the net balance change within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid in' not in finance_df.columns or 'Paid out' not in finance_df.columns:
        return "Insufficient data to calculate net balance."
    net_balance = finance_df['Paid in'].sum() - finance_df['Paid out'].sum()
    return f"Net balance change: ${net_balance:,.2f}"

def get_balance_on_date(data_path, target_date):
    """Get the account balance on a specific date."""
    finance_df = load_main_finance_data(data_path)
    if finance_df.empty or 'Date' not in finance_df.columns or 'Balance' not in finance_df.columns:
        return "Balance data not available."
    target_date = pd.to_datetime(target_date)
    balance_row = finance_df[finance_df['Date'] <= target_date].sort_values('Date').tail(1)
    if balance_row.empty:
        return f"No balance data available on or before {target_date.date()}."
    balance = balance_row['Balance'].iloc[0]
    return f"Balance on {target_date.date()}: ${balance:,.2f}"

def calculate_average_paid_out(data_path, start_date=None, end_date=None):
    """Calculate the average amount paid out per transaction within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "No paid out data available."
    average_paid_out = finance_df['Paid out'].mean()
    return f"Average paid out per transaction: ${average_paid_out:,.2f}"

def calculate_average_paid_in(data_path, start_date=None, end_date=None):
    """Calculate the average amount paid in per transaction within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid in' not in finance_df.columns:
        return "No paid in data available."
    average_paid_in = finance_df['Paid in'].mean()
    return f"Average paid in per transaction: ${average_paid_in:,.2f}"

def get_latest_balance(data_path):
    """Retrieve the most recent account balance."""
    finance_df = load_main_finance_data(data_path)
    if finance_df.empty or 'Balance' not in finance_df.columns:
        return "Balance data not available."
    latest_balance = finance_df['Balance'].iloc[-1]
    return f"Latest balance: ${latest_balance:,.2f}"

def get_transactions_by_type(data_path, transaction_type, start_date=None, end_date=None):
    """Retrieve transactions of a specific type within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Transaction type' not in finance_df.columns:
        return "Transaction data not available."
    filtered_df = finance_df[finance_df['Transaction type'].str.lower() == transaction_type.lower()]
    if filtered_df.empty:
        return f"No transactions found for type '{transaction_type}'."
    transactions = filtered_df[['Date', 'Description', 'Paid out', 'Paid in']].to_dict(orient='records')
    return transactions

def get_transactions_in_date_range(data_path, start_date, end_date):
    """Retrieve all transactions within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty:
        return "No transactions found in the specified date range."
    transactions = finance_df.to_dict(orient='records')
    return transactions

def calculate_monthly_expenses(data_path, year, month):
    """Calculate total expenses for a specific month and year."""
    finance_df = load_main_finance_data(data_path)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "Expense data not available."
    finance_df['Year'] = finance_df['Date'].dt.year
    finance_df['Month'] = finance_df['Date'].dt.month
    monthly_expenses = finance_df[
        (finance_df['Year'] == year) & (finance_df['Month'] == month)
    ]['Paid out'].sum()
    return f"Total expenses for {year}-{month:02d}: ${monthly_expenses:,.2f}"

def calculate_monthly_income(data_path, year, month):
    """Calculate total income for a specific month and year."""
    finance_df = load_main_finance_data(data_path)
    if finance_df.empty or 'Paid in' not in finance_df.columns:
        return "Income data not available."
    finance_df['Year'] = finance_df['Date'].dt.year
    finance_df['Month'] = finance_df['Date'].dt.month
    monthly_income = finance_df[
        (finance_df['Year'] == year) & (finance_df['Month'] == month)
    ]['Paid in'].sum()
    return f"Total income for {year}-{month:02d}: ${monthly_income:,.2f}"

def get_transaction_summary(data_path, start_date=None, end_date=None):
    """Provide a summary of transactions within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty:
        return "No transactions found in the specified date range."
    total_paid_out = finance_df['Paid out'].sum()
    total_paid_in = finance_df['Paid in'].sum()
    net_change = total_paid_in - total_paid_out
    summary = (
        f"Transaction Summary:\n"
        f"Total Paid Out: ${total_paid_out:,.2f}\n"
        f"Total Paid In: ${total_paid_in:,.2f}\n"
        f"Net Change: ${net_change:,.2f}"
    )
    return summary

def get_paypal_transactions(data_path, direction='To', start_date=None, end_date=None):
    """Retrieve PayPal transactions either sent ('To') or received ('From')."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty:
        return "PayPal transaction data not available."
    if direction not in ['To', 'From']:
        return "Invalid direction specified. Choose 'To' or 'From'."
    paypal_column = f"Paypal: {direction}"
    if paypal_column not in finance_df.columns:
        return f"Column '{paypal_column}' not found in data."
    paypal_transactions = finance_df[finance_df[paypal_column].notna()][['Date', 'Description', paypal_column]].to_dict(orient='records')
    if not paypal_transactions:
        return f"No PayPal transactions found for direction '{direction}'."
    return paypal_transactions

def get_top_expense_categories(data_path, top_n=5, start_date=None, end_date=None):
    """Identify the top N categories with the highest expenses."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Description' not in finance_df.columns or 'Paid out' not in finance_df.columns:
        return "Expense data not available."
    # Assuming 'Description' contains category information
    category_expenses = finance_df.groupby('Description')['Paid out'].sum().sort_values(ascending=False).head(top_n)
    top_categories = category_expenses.to_dict()
    return top_categories

def calculate_savings_rate(data_path, start_date=None, end_date=None):
    """Calculate the savings rate within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid in' not in finance_df.columns or 'Paid out' not in finance_df.columns:
        return "Insufficient data to calculate savings rate."
    total_income = finance_df['Paid in'].sum()
    total_expenses = finance_df['Paid out'].sum()
    if total_income == 0:
        return "Total income is zero, cannot calculate savings rate."
    savings_rate = (total_income - total_expenses) / total_income * 100
    return f"Savings rate: {savings_rate:.2f}%"

def categorize_transactions(data_path, start_date=None, end_date=None):
    """Categorize transactions based on description keywords."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Description' not in finance_df.columns:
        return "Transaction data not available."
    # Simple categorization based on keywords
    categories = {
        'Groceries': ['supermarket', 'grocery', 'market'],
        'Utilities': ['electricity', 'water', 'gas', 'utility'],
        'Entertainment': ['movie', 'cinema', 'concert', 'entertainment'],
        'Rent': ['rent'],
        'Dining': ['restaurant', 'cafe', 'dining'],
        'Transport': ['uber', 'taxi', 'transport', 'fuel']
    }
    def categorize(description):
        description = description.lower()
        for category, keywords in categories.items():
            if any(keyword in description for keyword in keywords):
                return category
        return 'Other'
    finance_df['Category'] = finance_df['Description'].apply(categorize)
    categorized = finance_df.groupby('Category')['Paid out'].sum().to_dict()
    return categorized

def calculate_budget_remaining(data_path, budget, start_date=None, end_date=None):
    """Calculate the remaining budget based on total expenses."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "Expense data not available."
    total_expenses = finance_df['Paid out'].sum()
    remaining_budget = budget - total_expenses
    return f"Remaining budget: ${remaining_budget:,.2f}"

def get_top_income_sources(data_path, top_n=5, start_date=None, end_date=None):
    """Identify the top N sources of income."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Description' not in finance_df.columns or 'Paid in' not in finance_df.columns:
        return "Income data not available."
    income_df = finance_df[finance_df['Paid in'] > 0]
    top_income = income_df.groupby('Description')['Paid in'].sum().sort_values(ascending=False).head(top_n)
    top_sources = top_income.to_dict()
    return top_sources

def calculate_monthly_savings(data_path, year, month):
    """Calculate the savings for a specific month and year."""
    finance_df = load_main_finance_data(data_path)
    if finance_df.empty or 'Paid in' not in finance_df.columns or 'Paid out' not in finance_df.columns:
        return "Insufficient data to calculate savings."
    finance_df['Year'] = finance_df['Date'].dt.year
    finance_df['Month'] = finance_df['Date'].dt.month
    monthly_data = finance_df[
        (finance_df['Year'] == year) & (finance_df['Month'] == month)
    ]
    total_income = monthly_data['Paid in'].sum()
    total_expenses = monthly_data['Paid out'].sum()
    savings = total_income - total_expenses
    return f"Savings for {year}-{month:02d}: ${savings:,.2f}"

def get_highest_expense_transaction(data_path, start_date=None, end_date=None):
    """Retrieve the transaction with the highest expense."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "Expense data not available."
    highest_expense = finance_df.loc[finance_df['Paid out'].idxmax()]
    return {
        'Date': highest_expense['Date'].date(),
        'Description': highest_expense['Description'],
        'Amount': highest_expense['Paid out']
    }

def get_lowest_expense_transaction(data_path, start_date=None, end_date=None):
    """Retrieve the transaction with the lowest expense."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "Expense data not available."
    lowest_expense = finance_df.loc[finance_df['Paid out'].idxmin()]
    return {
        'Date': lowest_expense['Date'].date(),
        'Description': lowest_expense['Description'],
        'Amount': lowest_expense['Paid out']
    }

def get_expenses_trend(data_path, start_date=None, end_date=None):
    """Provide a trend analysis of expenses over time."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "Expense data not available."
    finance_df['Month'] = finance_df['Date'].dt.to_period('M')
    trend = finance_df.groupby('Month')['Paid out'].sum().reset_index()
    trend['Month'] = trend['Month'].dt.to_timestamp()
    trend_dict = trend.to_dict(orient='records')
    return trend_dict

def calculate_total_transactions(data_path, start_date=None, end_date=None):
    """Calculate the total number of transactions within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty:
        return "No transactions found."
    total_transactions = len(finance_df)
    return f"Total number of transactions: {total_transactions}"

def get_average_transaction_amount(data_path, start_date=None, end_date=None):
    """Calculate the average transaction amount within the specified date range."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "Transaction data not available."
    average_amount = finance_df['Paid out'].mean()
    return f"Average transaction amount: ${average_amount:,.2f}"

def get_transactions_over_amount(data_path, amount, start_date=None, end_date=None):
    """Retrieve all transactions exceeding a specified amount."""
    finance_df = load_main_finance_data(data_path, start_date, end_date)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "Transaction data not available."
    high_transactions = finance_df[finance_df['Paid out'] > amount][['Date', 'Description', 'Paid out']].to_dict(orient='records')
    if not high_transactions:
        return f"No transactions exceeding ${amount:,.2f} found."
    return high_transactions

def get_monthly_expense_comparison(data_path, year):
    """Compare monthly expenses for a given year."""
    finance_df = load_main_finance_data(data_path)
    if finance_df.empty or 'Paid out' not in finance_df.columns:
        return "Expense data not available."
    finance_df['Month'] = finance_df['Date'].dt.month
    monthly_expenses = finance_df[finance_df['Date'].dt.year == year].groupby('Month')['Paid out'].sum()
    comparison = monthly_expenses.to_dict()
    return comparison

###############################################################################################################
# Credit Card Data Functions

def calculate_total_credit_spent(data_path, start_date=None, end_date=None):
    """Calculate the total credit spent within the specified date range."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    total_spent = cc_df['Amount'].sum()
    return f"Total credit spent: ${total_spent:,.2f}"

def calculate_average_credit_spent(data_path, start_date=None, end_date=None):
    """Calculate the average credit spent per transaction within the specified date range."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    average_spent = cc_df['Amount'].mean()
    return f"Average credit spent per transaction: ${average_spent:,.2f}"

def get_credit_transactions(data_path, start_date=None, end_date=None):
    """Retrieve all credit card transactions within the specified date range."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty:
        return "No credit card transactions found in the specified date range."
    transactions = cc_df.to_dict(orient='records')
    return transactions

def get_highest_credit_transaction(data_path, start_date=None, end_date=None):
    """Retrieve the credit card transaction with the highest amount."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    highest_spent = cc_df.loc[cc_df['Amount'].idxmax()]
    return {
        'Date': highest_spent['Date'].date(),
        'Description': highest_spent['Description'],
        'Amount': highest_spent['Amount']
    }

def get_lowest_credit_transaction(data_path, start_date=None, end_date=None):
    """Retrieve the credit card transaction with the lowest amount."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    lowest_spent = cc_df.loc[cc_df['Amount'].idxmin()]
    return {
        'Date': lowest_spent['Date'].date(),
        'Description': lowest_spent['Description'],
        'Amount': lowest_spent['Amount']
    }

def get_credit_spending_by_category(data_path, top_n=5, start_date=None, end_date=None):
    """Categorize and sum credit card spending by description keywords."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Description' not in cc_df.columns or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    categories = {
        'Groceries': ['supermarket', 'grocery', 'market'],
        'Utilities': ['electricity', 'water', 'gas', 'utility'],
        'Entertainment': ['movie', 'cinema', 'concert', 'entertainment'],
        'Dining': ['restaurant', 'cafe', 'dining'],
        'Transport': ['uber', 'taxi', 'transport', 'fuel'],
        'Shopping': ['amazon', 'store', 'retail'],
        'Health': ['pharmacy', 'health', 'gym'],
    }
    def categorize(description):
        description = description.lower()
        for category, keywords in categories.items():
            if any(keyword in description for keyword in keywords):
                return category
        return 'Other'
    cc_df['Category'] = cc_df['Description'].apply(categorize)
    category_spending = cc_df.groupby('Category')['Amount'].sum().sort_values(ascending=False).head(top_n)
    top_categories = category_spending.to_dict()
    return top_categories

def calculate_monthly_credit_spent(data_path, year, month):
    """Calculate total credit spent for a specific month and year."""
    cc_df = load_credit_card_data(data_path)
    if cc_df.empty or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    cc_df['Year'] = cc_df['Date'].dt.year
    cc_df['Month'] = cc_df['Date'].dt.month
    monthly_spent = cc_df[
        (cc_df['Year'] == year) & (cc_df['Month'] == month)
    ]['Amount'].sum()
    return f"Total credit spent in {year}-{month:02d}: ${monthly_spent:,.2f}"

def get_credit_spending_trend(data_path, start_date=None, end_date=None):
    """Provide a trend analysis of credit card spending over time."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    cc_df['Month'] = cc_df['Date'].dt.to_period('M')
    trend = cc_df.groupby('Month')['Amount'].sum().reset_index()
    trend['Month'] = trend['Month'].dt.to_timestamp()
    trend_dict = trend.to_dict(orient='records')
    return trend_dict

def calculate_total_credit_transactions(data_path, start_date=None, end_date=None):
    """Calculate the total number of credit card transactions within the specified date range."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty:
        return "No credit card transactions found."
    total_transactions = len(cc_df)
    return f"Total number of credit card transactions: {total_transactions}"

def get_average_credit_transaction_amount(data_path, start_date=None, end_date=None):
    """Calculate the average credit card transaction amount within the specified date range."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    average_amount = cc_df['Amount'].mean()
    return f"Average credit card transaction amount: ${average_amount:,.2f}"

def get_credit_transactions_over_amount(data_path, amount, start_date=None, end_date=None):
    """Retrieve all credit card transactions exceeding a specified amount."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    high_transactions = cc_df[cc_df['Amount'] > amount][['Date', 'Description', 'Amount']].to_dict(orient='records')
    if not high_transactions:
        return f"No credit card transactions exceeding ${amount:,.2f} found."
    return high_transactions

def get_top_credit_spenders(data_path, top_n=5, start_date=None, end_date=None):
    """Identify the top N merchants where the most credit was spent."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Description' not in cc_df.columns or 'Amount' not in cc_df.columns:
        return "Credit card spending data not available."
    top_spenders = cc_df.groupby('Description')['Amount'].sum().sort_values(ascending=False).head(top_n)
    top_spenders_dict = top_spenders.to_dict()
    return top_spenders_dict

def get_credit_spending_distribution(data_path, start_date=None, end_date=None):
    """Provide a distribution of credit card spending across different categories."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty or 'Amount' not in cc_df.columns or 'Description' not in cc_df.columns:
        return "Credit card spending data not available."
    categories = categorize_credit_spending(cc_df)
    distribution = cc_df.groupby('Category')['Amount'].sum().to_dict()
    return distribution

def categorize_credit_spending(cc_df):
    """Helper function to categorize credit card spending based on description."""
    categories = {
        'Groceries': ['supermarket', 'grocery', 'market'],
        'Utilities': ['electricity', 'water', 'gas', 'utility'],
        'Entertainment': ['movie', 'cinema', 'concert', 'entertainment'],
        'Dining': ['restaurant', 'cafe', 'dining'],
        'Transport': ['uber', 'taxi', 'transport', 'fuel'],
        'Shopping': ['amazon', 'store', 'retail'],
        'Health': ['pharmacy', 'health', 'gym'],
        'Travel': ['flight', 'hotel', 'travel', 'airbnb'],
    }
    def categorize(description):
        description = description.lower()
        for category, keywords in categories.items():
            if any(keyword in description for keyword in keywords):
                return category
        return 'Other'
    cc_df['Category'] = cc_df['Description'].apply(categorize)
    return cc_df

def get_credit_spending_summary(data_path, start_date=None, end_date=None):
    """Provide a summary of credit card spending within the specified date range."""
    cc_df = load_credit_card_data(data_path, start_date, end_date)
    if cc_df.empty:
        return "No credit card transactions found in the specified date range."
    total_spent = cc_df['Amount'].sum()
    total_transactions = len(cc_df)
    average_spent = cc_df['Amount'].mean()
    summary = (
        f"Credit Card Spending Summary:\n"
        f"Total Spent: ${total_spent:,.2f}\n"
        f"Total Transactions: {total_transactions}\n"
        f"Average Spent per Transaction: ${average_spent:,.2f}"
    )
    return summary

###############################################################################################################
# Additional Utility Functions

def get_yearly_financial_summary(main_data_path, cc_data_path, year):
    """Provide a comprehensive financial summary for a specific year, including both main and credit card data."""
    finance_summary = get_monthly_expenses(main_data_path, year, month=1)  # Placeholder, implement proper logic
    cc_summary = calculate_total_credit_spent(cc_data_path, start_date=f"{year}-01-01", end_date=f"{year}-12-31")
    summary = (
        f"Financial Summary for {year}:\n"
        f"{finance_summary}\n"
        f"{cc_summary}"
    )
    return summary

def get_financial_health_indicator(main_data_path, cc_data_path, start_date=None, end_date=None):
    """Calculate a financial health indicator based on income, expenses, and credit usage."""
    total_income = calculate_total_paid_in(main_data_path, start_date, end_date)
    total_expenses = calculate_total_paid_out(main_data_path, start_date, end_date)
    total_credit_spent = calculate_total_credit_spent(cc_data_path, start_date, end_date)
    
    # Extract numerical values from the returned strings
    income = float(re.findall(r'\$([0-9,]+\.\d{2})', total_income.replace(',', ''))[0]) if "Total paid in" in total_income else 0
    expenses = float(re.findall(r'\$([0-9,]+\.\d{2})', total_expenses.replace(',', ''))[0]) if "Total paid out" in total_expenses else 0
    credit_spent = float(re.findall(r'\$([0-9,]+\.\d{2})', total_credit_spent.replace(',', ''))[0]) if "Total credit spent" in total_credit_spent else 0
    
    if income == 0:
        return "Cannot calculate financial health indicator due to zero income."
    
    savings_rate = (income - expenses) / income * 100
    credit_usage_ratio = credit_spent / income * 100
    
    health_indicator = (
        f"Financial Health Indicator:\n"
        f"Savings Rate: {savings_rate:.2f}%\n"
        f"Credit Usage Ratio: {credit_usage_ratio:.2f}%"
    )
    return health_indicator

def get_financial_forecast(main_data_path, cc_data_path, months_ahead=3):
    """Provide a basic financial forecast based on historical data."""
    # Placeholder for a simple moving average forecast
    finance_df = load_main_finance_data(main_data_path)
    cc_df = load_credit_card_data(cc_data_path)
    
    if finance_df.empty or cc_df.empty:
        return "Insufficient data for forecasting."
    
    finance_df['Month'] = finance_df['Date'].dt.to_period('M')
    cc_df['Month'] = cc_df['Date'].dt.to_period('M')
    
    monthly_income = finance_df.groupby('Month')['Paid in'].sum()
    monthly_expenses = finance_df.groupby('Month')['Paid out'].sum()
    monthly_credit_spent = cc_df.groupby('Month')['Amount'].sum()
    
    forecast_income = monthly_income.mean() * months_ahead
    forecast_expenses = monthly_expenses.mean() * months_ahead
    forecast_credit_spent = monthly_credit_spent.mean() * months_ahead
    
    forecast = (
        f"Financial Forecast for next {months_ahead} months:\n"
        f"Estimated Total Income: ${forecast_income:,.2f}\n"
        f"Estimated Total Expenses: ${forecast_expenses:,.2f}\n"
        f"Estimated Total Credit Spent: ${forecast_credit_spent:,.2f}"
    )
    return forecast

###############################################################################################################

def get_stocks_shares_value():
    """Retrieve current stocks and shares portfolio value."""
    portfolio_values = load_portfolio_values(PORTFOLIO_VALUES_PATH)
    value = portfolio_values.get("label_83", 0.0)
    return f"Your current stocks and shares portfolio value is £{value:.2f}."

def get_lifetime_isa_value():
    """Retrieve lifetime ISA value."""
    portfolio_values = load_portfolio_values(PORTFOLIO_VALUES_PATH)
    value = portfolio_values.get("label_81", 0.0)
    return f"Your lifetime ISA value is £{value:.2f}."

def get_digital_assets_value():
    """Retrieve digital assets value (crypto, NFTs, etc.)."""
    portfolio_values = load_portfolio_values(PORTFOLIO_VALUES_PATH)
    value = portfolio_values.get("label_95", 0.0)
    return f"Your digital assets value (including crypto and NFTs) is £{value:.2f}."

def get_pension_value():
    """Retrieve pension value."""
    portfolio_values = load_portfolio_values(PORTFOLIO_VALUES_PATH)
    value = portfolio_values.get("label_80", 0.0)
    return f"Your pension value is £{value:.2f}."

def get_property_portfolio_value():
    """Retrieve property portfolio value."""
    portfolio_values = load_portfolio_values(PORTFOLIO_VALUES_PATH)
    value = portfolio_values.get("label_85", 0.0)
    return f"Your property portfolio value is £{value:.2f}."

def get_cash_available():
    """Retrieve cash available."""
    portfolio_values = load_portfolio_values(PORTFOLIO_VALUES_PATH)
    value = portfolio_values.get("label_111", 0.0)
    return f"You currently have £{value:.2f} in cash available."

def get_total_networth():
    """Retrieve total net worth."""
    portfolio_values = load_portfolio_values(PORTFOLIO_VALUES_PATH)
    value = portfolio_values.get("label_77", 0.0)
    return f"Your total net worth is £{value:.2f}."
