name: Update Nickel Price

on:
  schedule:
    - cron: "0 21 * * 1-5" # Weekdays at 21:00 UTC
  workflow_dispatch:

permissions:
  contents: write

jobs:
  update-nickel:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Install dependencies
        run: pip install requests

      - name: Run nickel updater
        env:
          METALS_API_KEY: ${{ secrets.METALS_API_KEY }}
        run: python update_nickel.py

      - name: Commit and push updated nickel.json
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add nickel.json
          git diff --cached --quiet || (git commit -m "chore(data): update nickel.json" && git push)
