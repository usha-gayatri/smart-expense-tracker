import sqlite3
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st


DATABASE_PATH = Path(__file__).resolve().parent / "expenses.db"


def create_table() -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                expense_date TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                amount REAL NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS budgets (
                month_key TEXT PRIMARY KEY,
                budget_amount REAL NOT NULL
            )
            """
        )


def add_expense(expense_date: date, category: str, description: str, amount: float) -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            INSERT INTO expenses (expense_date, category, description, amount)
            VALUES (?, ?, ?, ?)
            """,
            (expense_date.isoformat(), category, description, amount),
        )


def get_expenses() -> list[tuple]:
    with sqlite3.connect(DATABASE_PATH) as connection:
        return connection.execute(
            """
            SELECT id, expense_date, category, description, amount
            FROM expenses
            ORDER BY expense_date DESC, id DESC
            """
        ).fetchall()


def get_expenses_for_year(year: int) -> list[tuple]:
    start_date = f"{year:04d}-01-01"
    end_date = f"{year + 1:04d}-01-01"
    with sqlite3.connect(DATABASE_PATH) as connection:
        return connection.execute(
            """
            SELECT expense_date, category, amount
            FROM expenses
            WHERE expense_date >= ? AND expense_date < ?
            ORDER BY expense_date
            """,
            (start_date, end_date),
        ).fetchall()


def update_expense(
    expense_id: int,
    expense_date: date,
    category: str,
    description: str,
    amount: float,
) -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            UPDATE expenses
            SET expense_date = ?, category = ?, description = ?, amount = ?
            WHERE id = ?
            """,
            (expense_date.isoformat(), category, description, amount, expense_id),
        )


def delete_expense(expense_id: int) -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))


def get_budget(month_key: str) -> float:
    with sqlite3.connect(DATABASE_PATH) as connection:
        result = connection.execute(
            "SELECT budget_amount FROM budgets WHERE month_key = ?",
            (month_key,),
        ).fetchone()
    return float(result[0]) if result else 0.0


def set_budget(month_key: str, budget_amount: float) -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            INSERT INTO budgets (month_key, budget_amount)
            VALUES (?, ?)
            ON CONFLICT(month_key) DO UPDATE SET
                budget_amount = excluded.budget_amount
            """,
            (month_key, budget_amount),
        )


create_table()

st.set_page_config(page_title="Smart Expense Tracker", page_icon="💰")
expenses = get_expenses()

expenses_df = pd.DataFrame(
    expenses,
    columns=["ID", "Date", "Category", "Description", "Amount"],
)

if not expenses_df.empty:
    expenses_df["Date"] = pd.to_datetime(expenses_df["Date"])
    expenses_df["Amount"] = pd.to_numeric(expenses_df["Amount"], errors="coerce").fillna(0)

today = date.today()
current_month_start = pd.Timestamp(today.year, today.month, 1)
current_month_key = today.strftime("%Y-%m")
current_month_name = today.strftime("%B %Y")

if expenses_df.empty:
    current_month_df = expenses_df
else:
    next_month_start = current_month_start + pd.offsets.MonthBegin(1)
    current_month_df = expenses_df[
        (expenses_df["Date"] >= current_month_start)
        & (expenses_df["Date"] < next_month_start)
    ]

current_month_total = (
    float(current_month_df["Amount"].sum()) if not current_month_df.empty else 0.0
)
current_month_transactions = len(current_month_df)

if current_month_df.empty:
    highest_category = "No expenses"
else:
    category_totals = current_month_df.groupby("Category", as_index=False)["Amount"].sum()
    highest_category_row = category_totals.sort_values(
        "Amount", ascending=False
    ).iloc[0]
    highest_category = highest_category_row["Category"]


def format_rupees(amount: float) -> str:
    return f"₹{amount:,.2f}"


def display_date(expense_date: str) -> str:
    parsed_date = date.fromisoformat(expense_date)
    date_format = st.session_state.get("expense_date_format", "DD MMM YYYY")
    if date_format == "YYYY-MM-DD":
        return parsed_date.strftime("%Y-%m-%d")
    return parsed_date.strftime("%d %b %Y")


def render_expenses() -> None:
    add_column, table_column = st.columns([1, 2])

    with add_column:
        st.subheader("Add Expense")
        with st.form("expense_form"):
            expense_date = st.date_input("Date", value=date.today())
            category = st.selectbox(
                "Category",
                ["Food", "Transport", "Shopping", "Bills", "Health", "Other"],
            )
            description = st.text_input("Description")
            amount = st.number_input("Amount (₹)", min_value=0.01, step=1.0)
            submitted = st.form_submit_button(
                "Add Expense",
                width="stretch",
            )

        if submitted:
            if not description.strip():
                st.warning("Please enter a description.")
            else:
                add_expense(
                    expense_date,
                    category,
                    description.strip(),
                    float(amount),
                )
                st.success("Expense saved!")
                st.rerun()

    with table_column:
        st.subheader("Saved Expenses")
        if not expenses:
            st.info("No expenses yet.")
            return

        for expense_id, expense_date, category, expense_description, amount in expenses:
            readable_date = display_date(expense_date)
            with st.expander(
                f"{readable_date} | {category} | {expense_description} | "
                f"{format_rupees(amount)}"
            ):
                with st.form(f"edit_expense_{expense_id}"):
                    edit_date = st.date_input(
                        "Date",
                        value=date.fromisoformat(expense_date),
                        key=f"edit_date_{expense_id}",
                    )
                    categories = [
                        "Food",
                        "Transport",
                        "Shopping",
                        "Bills",
                        "Health",
                        "Other",
                    ]
                    edit_category = st.selectbox(
                        "Category",
                        categories,
                        index=categories.index(category) if category in categories else 5,
                        key=f"edit_category_{expense_id}",
                    )
                    edit_description = st.text_input(
                        "Description",
                        value=expense_description,
                        key=f"edit_description_{expense_id}",
                    )
                    edit_amount = st.number_input(
                        "Amount (₹)",
                        min_value=0.01,
                        step=1.0,
                        value=float(amount),
                        key=f"edit_amount_{expense_id}",
                    )
                    edit_submitted = st.form_submit_button(
                        "Save Changes",
                        width="stretch",
                    )

                if edit_submitted:
                    if not edit_description.strip():
                        st.warning("Please enter a description.")
                    else:
                        update_expense(
                            expense_id,
                            edit_date,
                            edit_category,
                            edit_description.strip(),
                            float(edit_amount),
                        )
                        st.success("Expense updated!")
                        st.rerun()

                st.divider()
                confirm_delete = st.checkbox(
                    "Confirm deletion",
                    key=f"confirm_delete_{expense_id}",
                )
                if st.button(
                    "Delete Expense",
                    key=f"delete_expense_{expense_id}",
                    type="secondary",
                    width="stretch",
                ):
                    if confirm_delete:
                        delete_expense(expense_id)
                        st.success("Expense deleted!")
                        st.rerun()
                    else:
                        st.warning("Please check 'Confirm deletion' before deleting.")


def style_analytics_chart(chart):
    return (
        chart.properties(
            background="#1F2937",
            padding={"top": 12, "right": 12, "bottom": 12, "left": 12},
        )
        .configure_view(stroke="#374151")
        .configure_axis(
            labelColor="#F9FAFB",
            titleColor="#F9FAFB",
            gridColor="#374151",
        )
    )


def render_analytics() -> None:
    st.title("Analytics")
    st.caption("Explore monthly history, yearly totals, and category trends.")

    current_year = today.year
    years_in_database = (
        [int(year) for year in expenses_df["Date"].dt.year]
        if not expenses_df.empty
        else []
    )
    previous_years = [year for year in years_in_database if year <= current_year]
    first_year = min([current_year - 4] + previous_years)
    year_options = list(range(current_year, first_year - 1, -1))
    selected_year = st.selectbox(
        "Select year",
        year_options,
        key="analytics_year",
    )

    yearly_expenses = get_expenses_for_year(selected_year)
    yearly_df = pd.DataFrame(
        yearly_expenses,
        columns=["Date", "Category", "Amount"],
    )
    if not yearly_df.empty:
        yearly_df["Date"] = pd.to_datetime(yearly_df["Date"])
        yearly_df["Amount"] = pd.to_numeric(
            yearly_df["Amount"],
            errors="coerce",
        ).fillna(0)
        yearly_df["Month Number"] = yearly_df["Date"].dt.month

    month_names = pd.date_range(
        start=f"{selected_year}-01-01",
        periods=12,
        freq="MS",
    ).strftime("%B").tolist()
    if yearly_df.empty:
        month_amounts = {}
    else:
        month_amounts = (
            yearly_df.groupby("Month Number")["Amount"].sum().to_dict()
        )

    monthly_summary = pd.DataFrame(
        {
            "Month Number": list(range(1, 13)),
            "Month": month_names,
            "Amount": [
                float(month_amounts.get(month_number, 0.0))
                for month_number in range(1, 13)
            ],
        }
    )
    yearly_total = float(monthly_summary["Amount"].sum())
    transaction_count = len(yearly_df)
    average_monthly_spending = yearly_total / 12
    average_transaction = (
        yearly_total / transaction_count if transaction_count else 0.0
    )

    st.subheader(f"{selected_year} Yearly Spending Overview")
    summary_columns = st.columns(4)
    with summary_columns[0]:
        st.metric("Total Yearly Spending", format_rupees(yearly_total))
    with summary_columns[1]:
        st.metric("Average Monthly Spending", format_rupees(average_monthly_spending))
    with summary_columns[2]:
        st.metric("Transactions", f"{transaction_count}")
    with summary_columns[3]:
        st.metric("Average Transaction", format_rupees(average_transaction))

    monthly_chart = style_analytics_chart(
        alt.Chart(monthly_summary)
        .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
        .encode(
            x=alt.X("Month:N", sort=month_names, title="Month"),
            y=alt.Y("Amount:Q", title="Spending (₹)"),
            color=alt.value("#34D399"),
            tooltip=[
                alt.Tooltip("Month:N"),
                alt.Tooltip("Amount:Q", format=",.2f", title="Amount (₹)"),
            ],
        )
    )
    st.altair_chart(monthly_chart, width="stretch")

    st.subheader("Month-wise Spending")
    monthly_display = monthly_summary[["Month", "Amount"]].copy()
    monthly_display["Amount"] = monthly_display["Amount"].apply(format_rupees)
    st.dataframe(monthly_display, width="stretch", hide_index=True)

    if yearly_df.empty:
        st.info(f"No expenses were recorded in {selected_year}. Monthly amounts are zero.")
    else:
        category_totals = (
            yearly_df.groupby("Category", as_index=False)["Amount"]
            .sum()
            .sort_values("Amount", ascending=False)
        )

        st.subheader("Category-wise Yearly Spending")
        category_chart = style_analytics_chart(
            alt.Chart(category_totals)
            .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
            .encode(
                x=alt.X("Category:N", title="Category"),
                y=alt.Y("Amount:Q", title="Spending (₹)"),
                color=alt.value("#60A5FA"),
                tooltip=[
                    alt.Tooltip("Category:N"),
                    alt.Tooltip("Amount:Q", format=",.2f", title="Amount (₹)"),
                ],
            )
        )
        st.altair_chart(category_chart, width="stretch")

        category_display = category_totals.copy()
        category_display["Amount"] = category_display["Amount"].apply(format_rupees)
        st.dataframe(category_display, width="stretch", hide_index=True)

        category_trends = yearly_df.copy()
        category_trends["Month"] = category_trends["Month Number"].map(
            dict(enumerate(month_names, start=1))
        )
        category_trends = (
            category_trends.groupby(["Month", "Category"], as_index=False)["Amount"]
            .sum()
        )

        st.subheader("Category Trends")
        category_trend_chart = style_analytics_chart(
            alt.Chart(category_trends)
            .mark_bar()
            .encode(
                x=alt.X("Month:N", sort=month_names, title="Month"),
                y=alt.Y("Amount:Q", title="Spending (₹)"),
                color=alt.Color(
                    "Category:N",
                    scale=alt.Scale(
                        range=[
                            "#34D399",
                            "#60A5FA",
                            "#FBBF24",
                            "#F87171",
                            "#A78BFA",
                            "#F472B6",
                        ]
                    ),
                    legend=alt.Legend(
                        titleColor="#F9FAFB",
                        labelColor="#F9FAFB",
                    ),
                ),
                tooltip=[
                    alt.Tooltip("Month:N"),
                    alt.Tooltip("Category:N"),
                    alt.Tooltip("Amount:Q", format=",.2f", title="Amount (₹)"),
                ],
            )
        )
        st.altair_chart(category_trend_chart, width="stretch")

    if not expenses_df.empty:
        yearly_totals = expenses_df.copy()
        yearly_totals["Year"] = yearly_totals["Date"].dt.year.astype(str)
        yearly_totals = (
            yearly_totals.groupby("Year", as_index=False)["Amount"]
            .sum()
            .sort_values("Year")
        )
        st.subheader("Year-over-Year Spending")
        year_chart = style_analytics_chart(
            alt.Chart(yearly_totals)
            .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
            .encode(
                x=alt.X("Year:N", sort=None, title="Year"),
                y=alt.Y("Amount:Q", title="Spending (₹)"),
                color=alt.value("#A78BFA"),
                tooltip=[
                    alt.Tooltip("Year:N"),
                    alt.Tooltip("Amount:Q", format=",.2f", title="Amount (₹)"),
                ],
            )
        )
        st.altair_chart(year_chart, width="stretch")


st.markdown(
    """
    <style>
    :root {
        color-scheme: dark;
    }
    .stApp {
        background-color: #111827;
        color: #F9FAFB;
    }
    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
        max-width: 1400px;
    }
    [data-testid="stRadio"] > div[role="radiogroup"] {
        display: flex;
        flex-wrap: wrap;
        gap: 0.45rem;
        padding: 0.45rem;
        background: #1F2937;
        border: 1px solid #374151;
        border-radius: 12px;
    }
    [data-testid="stRadio"] > div[role="radiogroup"] label {
        background: transparent;
        border-radius: 8px;
        padding: 0.35rem 0.8rem;
        margin: 0;
    }
    [data-testid="stRadio"] > div[role="radiogroup"] label:has(input:checked) {
        background: #34D399;
        color: #111827 !important;
    }
    [data-testid="stRadio"] > div[role="radiogroup"] label:has(input:checked) p {
        color: #111827 !important;
        font-weight: 700;
    }
    h1, h2, h3, h4, p, label, span, div {
        color: #F9FAFB;
    }
    .caption, [data-testid="stCaptionContainer"] {
        color: #9CA3AF !important;
    }
    [data-testid="stMetric"] {
        background-color: #1F2937;
        border: 1px solid #374151;
        border-radius: 12px;
        padding: 18px;
    }
    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] p {
        color: #9CA3AF !important;
    }
    [data-testid="stMetricValue"] {
        color: #F9FAFB !important;
    }
    [data-testid="stMetricDelta"] {
        color: #34D399 !important;
    }
    [data-testid="stForm"] {
        background-color: #1F2937;
        border: 1px solid #374151;
        border-radius: 12px;
        padding: 16px;
    }
    [data-baseweb="input"],
    [data-baseweb="select"] > div,
    [data-baseweb="base-input"] {
        background-color: #374151 !important;
        border-color: #4B5563 !important;
        color: #F9FAFB !important;
    }
    input, textarea {
        color: #F9FAFB !important;
        background-color: #374151 !important;
    }
    [data-baseweb="popover"] {
        background-color: #1F2937 !important;
    }
    [role="option"] {
        background-color: #1F2937;
        color: #F9FAFB;
    }
    [role="option"]:hover {
        background-color: #374151;
    }
    .stButton > button,
    .stFormSubmitButton > button {
        background-color: #34D399;
        color: #111827;
        border: none;
        border-radius: 8px;
        font-weight: 700;
    }
    .stButton > button:hover,
    .stFormSubmitButton > button:hover {
        background-color: #6EE7B7;
        color: #111827;
        border: none;
    }
    [data-testid="stExpander"] {
        background-color: #1F2937;
        border: 1px solid #374151;
        border-radius: 10px;
        color: #F9FAFB;
    }
    [data-testid="stExpander"] summary {
        color: #F9FAFB;
    }
    [data-testid="stTable"],
    [data-testid="stDataFrame"] {
        background-color: #1F2937;
        color: #F9FAFB;
    }
    [data-testid="stDataFrame"] * {
        color: #F9FAFB !important;
    }
    [data-testid="stDataFrame"] [role="columnheader"],
    [data-testid="stDataFrame"] [role="gridcell"] {
        background-color: #1F2937 !important;
        border-color: #374151 !important;
    }
    [data-testid="stProgress"] > div > div {
        background-color: #374151;
    }
    [data-testid="stProgress"] > div > div > div {
        background-color: #34D399;
    }
    [data-testid="stAlert"] {
        background-color: #1F2937;
        border: 1px solid #374151;
        color: #F9FAFB;
    }
    [data-testid="stAlert"] p,
    [data-testid="stAlert"] span {
        color: #F9FAFB;
    }
    hr {
        border-color: #374151;
    }
    @media (max-width: 700px) {
        .block-container {
            padding-left: 1rem;
            padding-right: 1rem;
        }
        [data-testid="stRadio"] > div[role="radiogroup"] {
            justify-content: center;
        }
    }
    ::-webkit-scrollbar {
        width: 10px;
    }
    ::-webkit-scrollbar-track {
        background: #111827;
    }
    ::-webkit-scrollbar-thumb {
        background: #374151;
        border-radius: 8px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown("### 💳 Smart Expense Tracker")
st.caption("Personal finance, made clear")
selected_page = st.radio(
    "Main navigation",
    ["Dashboard", "Expenses", "Analytics", "Settings"],
    horizontal=True,
    label_visibility="collapsed",
    key="main_navigation",
)

st.divider()

if selected_page == "Expenses":
    st.title("Expenses")
    st.caption("Add, review, edit, or remove your transactions.")
    render_expenses()
    st.stop()

if selected_page == "Analytics":
    render_analytics()
    st.stop()

if selected_page == "Settings":
    st.title("Settings")
    st.caption("Manage your display preferences.")
    currency_column, preference_column = st.columns(2)

    with currency_column:
        st.subheader("Currency")
        st.metric("Display currency", "INR (₹)")
        st.caption("All amounts are shown in Indian Rupees.")

    with preference_column:
        st.subheader("App preferences")
        st.selectbox(
            "Expense date format",
            ["DD MMM YYYY", "YYYY-MM-DD"],
            key="expense_date_format",
        )
        st.info("Premium dark theme is enabled for the whole application.")

    st.subheader("Your data")
    st.caption("Expenses and monthly budgets are stored locally in expenses.db.")
    st.stop()

st.title("Dashboard")
st.caption("A clear overview of your spending")

st.subheader("Monthly Budget")
budget_column, budget_hint_column = st.columns([1, 2])
saved_budget = get_budget(current_month_key)

with budget_column:
    with st.form("monthly_budget_form"):
        monthly_budget = st.number_input(
            "Monthly Budget (₹)",
            min_value=0.0,
            step=1000.0,
            value=saved_budget,
        )
        budget_submitted = st.form_submit_button(
            "Save Monthly Budget",
            width="stretch",
        )

    if budget_submitted:
        set_budget(current_month_key, float(monthly_budget))
        saved_budget = float(monthly_budget)
        st.success(f"Budget saved for {current_month_name}")
        st.rerun()

with budget_hint_column:
    st.markdown("##### Keep your monthly spending on track")
    st.caption(
        "Your budget is saved for this month. Expenses and remaining balance "
        "update automatically as transactions change."
    )

remaining_balance = saved_budget - current_month_total
if saved_budget > 0:
    budget_utilization = (current_month_total / saved_budget) * 100
    progress_value = min(current_month_total / saved_budget, 1.0)
else:
    budget_utilization = 0.0
    progress_value = 0.0

budget_metric_columns = st.columns(4)
with budget_metric_columns[0]:
    st.metric("Monthly Budget", format_rupees(saved_budget))
with budget_metric_columns[1]:
    st.metric("Total Expenses", format_rupees(current_month_total))
with budget_metric_columns[2]:
    st.metric("Remaining Balance", format_rupees(remaining_balance))
with budget_metric_columns[3]:
    st.metric("Budget Used", f"{budget_utilization:.1f}%")

st.progress(progress_value, text=f"{budget_utilization:.1f}% of monthly budget used")

if saved_budget <= 0:
    st.info("Set a monthly budget to start tracking budget utilization.")
elif budget_utilization >= 100:
    exceeded_by = current_month_total - saved_budget
    st.error(
        f"Budget exceeded by {format_rupees(max(exceeded_by, 0))} "
        f"for {current_month_name}."
    )
elif budget_utilization >= 80:
    remaining = saved_budget - current_month_total
    st.warning(
        f"Budget warning: {budget_utilization:.1f}% used. "
        f"{format_rupees(remaining)} remains."
    )

st.divider()

st.subheader("Monthly Overview")
metric_columns = st.columns(3)

with metric_columns[0]:
    st.metric("This Month's Expenses", format_rupees(current_month_total))

with metric_columns[1]:
    st.metric("Transactions", f"{current_month_transactions}")

with metric_columns[2]:
    st.metric("Highest Spending Category", highest_category)

st.divider()

chart_columns = st.columns(2)

with chart_columns[0]:
    st.subheader("Spending by Category")
    if current_month_df.empty:
        st.info("No category spending for this month.")
    else:
        pie_data = (
            current_month_df.groupby("Category", as_index=False)["Amount"].sum()
        )
        pie_chart = (
            alt.Chart(pie_data)
            .mark_arc(innerRadius=55)
            .encode(
                theta=alt.Theta(field="Amount", type="quantitative"),
                color=alt.Color(
                    field="Category",
                    type="nominal",
                    scale=alt.Scale(range=["#34D399", "#60A5FA", "#FBBF24", "#F87171", "#A78BFA", "#F472B6"]),
                    legend=alt.Legend(titleColor="#F9FAFB", labelColor="#F9FAFB"),
                ),
                tooltip=[
                    alt.Tooltip("Category:N"),
                    alt.Tooltip("Amount:Q", format=",.2f", title="Amount (₹)"),
                ],
            )
            .properties(
                background="#1F2937",
                padding={"top": 12, "right": 12, "bottom": 12, "left": 12},
            )
            .configure_view(stroke="#374151")
            .configure_axis(
                labelColor="#F9FAFB",
                titleColor="#F9FAFB",
            )
        )
        st.altair_chart(pie_chart, width="stretch")

with chart_columns[1]:
    st.subheader("Monthly Spending")
    if expenses_df.empty:
        st.info("No monthly spending data yet.")
    else:
        monthly_data = expenses_df.copy()
        monthly_data["Month"] = monthly_data["Date"].dt.to_period("M").astype(str)
        monthly_data = (
            monthly_data.groupby("Month", as_index=False)["Amount"].sum()
            .sort_values("Month")
        )
        bar_chart = (
            alt.Chart(monthly_data)
            .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
            .encode(
                x=alt.X("Month:N", sort=None, title="Month"),
                y=alt.Y("Amount:Q", title="Amount (₹)"),
                tooltip=[
                    alt.Tooltip("Month:N"),
                    alt.Tooltip("Amount:Q", format=",.2f", title="Amount (₹)"),
                ],
                color=alt.value("#34D399"),
            )
            .properties(
                background="#1F2937",
                padding={"top": 12, "right": 12, "bottom": 12, "left": 12},
            )
            .configure_view(stroke="#374151")
            .configure_axis(
                labelColor="#F9FAFB",
                titleColor="#F9FAFB",
                gridColor="#374151",
            )
        )
        st.altair_chart(bar_chart, width="stretch")

st.divider()

st.subheader("Recent Transactions")
if expenses:
    recent_expenses = pd.DataFrame(
        [
            {
                "Date": display_date(expense_date),
                "Category": category,
                "Description": description,
                "Amount": format_rupees(amount),
            }
            for _, expense_date, category, description, amount in expenses[:5]
        ]
    )
    st.dataframe(recent_expenses, width="stretch", hide_index=True)
else:
    st.info("No expenses yet. Add your first transaction from the Expenses section.")
