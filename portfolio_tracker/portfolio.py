#!/usr/bin/env python3
"""
portfolio.py - Investment portfolio tracker.

Enter stock tickers, buy prices and share quantities. The program:
  * checks each ticker against the S&P 500 list (sp500_companies.csv),
  * looks up a current price (sample CSV by default, or live with --live),
  * calculates invested capital, market value and % gain/loss per holding,
  * appends a timestamped summary to portfolio_summary.csv.

Usage:
    python portfolio.py                       # interactive entry
    python portfolio.py --positions my.csv    # load positions from a CSV
    python portfolio.py --live                # live prices via yfinance
"""

import argparse
import csv
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONSTITUENTS = os.path.join(HERE, "sp500_companies.csv")
DEFAULT_PRICES = os.path.join(HERE, "sample_prices.csv")
DEFAULT_OUTPUT = os.path.join(HERE, "portfolio_summary.csv")

SUMMARY_FIELDS = [
    "timestamp", "ticker", "company", "sector", "shares",
    "buy_price", "current_price", "invested", "market_value",
    "gain_loss", "gain_loss_pct",
]


# --------------------------------------------------------------------------
# Loading reference data
# --------------------------------------------------------------------------
def load_constituents(path):
    """Return {SYMBOL: {"name": ..., "sector": ...}} from the S&P 500 CSV."""
    companies = {}
    if not os.path.exists(path):
        print(f"[warn] Company list not found at {path}; tickers won't be checked.")
        return companies
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            symbol = (row.get("Symbol") or "").strip().upper()
            if symbol:
                companies[symbol] = {
                    "name": row.get("Security", "").strip(),
                    "sector": row.get("GICS Sector", "").strip(),
                }
    return companies


def load_price_csv(path):
    """Return {SYMBOL: price} from a CSV with columns Symbol,Price."""
    prices = {}
    if not os.path.exists(path):
        return prices
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                prices[row["Symbol"].strip().upper()] = float(row["Price"])
            except (KeyError, ValueError):
                continue  # skip malformed rows
    return prices


def fetch_live_price(symbol):
    """Return the latest price from Yahoo Finance, or None if unavailable."""
    try:
        import yfinance as yf
    except ImportError:
        print("[warn] yfinance is not installed (pip install yfinance).")
        return None
    try:
        # Yahoo uses '-' where the S&P list uses '.', e.g. BRK.B -> BRK-B
        history = yf.Ticker(symbol.replace(".", "-")).history(period="5d")
        if history.empty:
            return None
        return float(history["Close"].iloc[-1])
    except Exception as exc:  # network errors, bad symbols, etc.
        print(f"[warn] Live lookup failed for {symbol}: {exc}")
        return None


# --------------------------------------------------------------------------
# Portfolio building
# --------------------------------------------------------------------------
def add_position(portfolio, ticker, shares, buy_price):
    """Add shares to the portfolio dict. Repeat buys are merged at average cost."""
    ticker = ticker.strip().upper()
    if ticker in portfolio:
        old = portfolio[ticker]
        total_shares = old["shares"] + shares
        avg_cost = (old["shares"] * old["buy_price"] + shares * buy_price) / total_shares
        portfolio[ticker] = {"shares": total_shares, "buy_price": avg_cost}
    else:
        portfolio[ticker] = {"shares": shares, "buy_price": buy_price}


def ask_positive_number(prompt):
    while True:
        raw = input(prompt).strip().replace(",", "")
        try:
            value = float(raw)
            if value > 0:
                return value
        except ValueError:
            pass
        print("  Please enter a number greater than 0.")


def enter_positions_interactively(companies):
    portfolio = {}
    print("\nEnter your holdings. Press Enter on an empty ticker to finish.\n")
    while True:
        ticker = input("Ticker symbol: ").strip().upper()
        if not ticker:
            break
        if companies and ticker not in companies:
            answer = input(f"  {ticker} is not in the S&P 500 list. Add it anyway? [y/N]: ")
            if answer.strip().lower() != "y":
                continue
        elif ticker in companies:
            print(f"  -> {companies[ticker]['name']} ({companies[ticker]['sector']})")
        buy_price = ask_positive_number("  Buy price per share: ")
        shares = ask_positive_number("  Number of shares: ")
        add_position(portfolio, ticker, shares, buy_price)
        print()
    return portfolio


def load_positions_file(path):
    """Read positions from a CSV with columns Ticker,Shares,BuyPrice."""
    portfolio = {}
    with open(path, newline="", encoding="utf-8") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            try:
                add_position(portfolio, row["Ticker"],
                             float(row["Shares"]), float(row["BuyPrice"]))
            except (KeyError, ValueError):
                print(f"[warn] Skipping bad row {line_no} in {path}: {row}")
    return portfolio


# --------------------------------------------------------------------------
# Calculations
# --------------------------------------------------------------------------
def get_current_price(ticker, price_table, live):
    if live:
        price = fetch_live_price(ticker)
        if price is not None:
            return price
    if ticker in price_table:
        return price_table[ticker]
    # Last resort: ask the user so the holding is not silently dropped
    return ask_positive_number(f"No price found for {ticker}. Enter current price: ")


def evaluate(portfolio, companies, price_table, live=False):
    """Return (rows, totals) with per-holding and whole-portfolio figures."""
    rows = []
    total_invested = total_value = 0.0
    for ticker, pos in portfolio.items():
        current = get_current_price(ticker, price_table, live)
        invested = pos["shares"] * pos["buy_price"]
        value = pos["shares"] * current
        gain = value - invested
        info = companies.get(ticker, {})
        rows.append({
            "ticker": ticker,
            "company": info.get("name", "Unknown"),
            "sector": info.get("sector", "Unknown"),
            "shares": pos["shares"],
            "buy_price": pos["buy_price"],
            "current_price": current,
            "invested": invested,
            "market_value": value,
            "gain_loss": gain,
            "gain_loss_pct": (gain / invested * 100) if invested else 0.0,
        })
        total_invested += invested
        total_value += value

    total_gain = total_value - total_invested
    totals = {
        "invested": total_invested,
        "market_value": total_value,
        "gain_loss": total_gain,
        "gain_loss_pct": (total_gain / total_invested * 100) if total_invested else 0.0,
    }
    return rows, totals


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
def print_report(rows, totals):
    header = f"{'Ticker':<7}{'Shares':>10}{'Buy':>11}{'Current':>11}{'Invested':>14}{'Value':>14}{'Gain/Loss':>14}{'%':>9}"
    print("\n" + header)
    print("-" * len(header))
    for r in rows:
        print(f"{r['ticker']:<7}{r['shares']:>10,.2f}{r['buy_price']:>11,.2f}"
              f"{r['current_price']:>11,.2f}{r['invested']:>14,.2f}"
              f"{r['market_value']:>14,.2f}{r['gain_loss']:>+14,.2f}"
              f"{r['gain_loss_pct']:>+8.2f}%")
    print("-" * len(header))
    print(f"{'TOTAL':<39}{totals['invested']:>14,.2f}{totals['market_value']:>14,.2f}"
          f"{totals['gain_loss']:>+14,.2f}{totals['gain_loss_pct']:>+8.2f}%\n")


def write_summary(rows, totals, path):
    """Append this run to the summary CSV (header written only for a new file)."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    new_file = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        if new_file:
            writer.writeheader()
        for r in rows:
            writer.writerow({
                "timestamp": timestamp,
                **{k: r[k] for k in ("ticker", "company", "sector")},
                "shares": round(r["shares"], 4),
                **{k: round(r[k], 2) for k in ("buy_price", "current_price", "invested",
                                               "market_value", "gain_loss", "gain_loss_pct")},
            })
        writer.writerow({
            "timestamp": timestamp, "ticker": "TOTAL", "company": "", "sector": "",
            "shares": "", "buy_price": "", "current_price": "",
            **{k: round(totals[k], 2) for k in ("invested", "market_value",
                                                "gain_loss", "gain_loss_pct")},
        })
    return path


# --------------------------------------------------------------------------
def main(argv=None):
    parser = argparse.ArgumentParser(description="Track an investment portfolio.")
    parser.add_argument("--positions", help="CSV of holdings (Ticker,Shares,BuyPrice)")
    parser.add_argument("--constituents", default=DEFAULT_CONSTITUENTS,
                        help="S&P 500 company list CSV")
    parser.add_argument("--prices", default=DEFAULT_PRICES,
                        help="CSV of current prices (Symbol,Price)")
    parser.add_argument("--live", action="store_true",
                        help="fetch live prices with yfinance, falling back to --prices")
    parser.add_argument("--output", default=DEFAULT_OUTPUT,
                        help="summary CSV to append to")
    args = parser.parse_args(argv)

    companies = load_constituents(args.constituents)
    price_table = load_price_csv(args.prices)

    if args.positions:
        portfolio = load_positions_file(args.positions)
    else:
        portfolio = enter_positions_interactively(companies)

    if not portfolio:
        print("No holdings entered. Nothing to do.")
        return 0

    rows, totals = evaluate(portfolio, companies, price_table, live=args.live)
    print_report(rows, totals)
    write_summary(rows, totals, args.output)
    print(f"Summary appended to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
