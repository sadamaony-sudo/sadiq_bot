name: bot
on:
  schedule:
    - cron: "*/5 * * * *"
  workflow_dispatch:
concurrency:
  group: bot
permissions:
  contents: write
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 358
    steps:
      - uses: actions/checkout@v4
      - run: sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg
      - run: python -m pip install -r requirements.txt
      - run: timeout 21000 python main.py
        continue-on-error: true
        env:
          BOT_TOKEN: ${{ secrets.BOT_TOKEN }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}
          OWNER_ID: ${{ secrets.OWNER_ID }}
          WALLET_NUMBER: ${{ secrets.WALLET_NUMBER }}
          TAVILY_API_KEY: ${{ secrets.TAVILY_API_KEY }}
