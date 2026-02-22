# ⚡ Colors Auction — Auction Optimization Tool

An intelligent auction management system for team-based sports competitions. Captains bid on athletes using a fixed virtual budget while the system estimates athlete values and recommends optimal bids based on market dynamics, competitive pressure, and team strength.

## Features

- **Smart Bid Recommendations**: Market-rate analysis, scarcity premiums, and competitive ceiling calculations
- **Real-time Dashboard**: Live standings, budget tracking, and pick history
- **Budget Planning**: Optimal player acquisition strategy based on remaining budget
- **What-If Analysis**: Explore bid scenarios before committing
- **Undo Support**: Revert picks if needed

## Tech Stack

- **Backend**: Flask (Python)
- **Frontend**: Vanilla HTML/CSS/JavaScript
- **Deployment**: Google Cloud Run (via Firebase)

## Local Setup

1. Clone the repository:
```bash
git clone https://github.com/Mohith1904/Colors_Auction.git
cd Colors_Auction
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Run locally:
```bash
python app.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser.

## Deployment to Firebase Cloud Run

### Prerequisites
- Google Cloud project (`colors-auction`) already created ✓
- Firebase CLI: `npm install -g firebase-tools`
- Authenticated: `firebase login` ✓

### Deploy to Cloud Run

Run this command in your project folder:

```bash
gcloud run deploy colors-auction --source . --platform managed --region asia-south1 --allow-unauthenticated
```

**First time?** Install gcloud CLI: https://cloud.google.com/sdk/docs/quickstart

Your live app URL will be shown in the output.

## Project Structure

```
├── app.py                 # Flask backend + auction logic
├── requirements.txt       # Python dependencies
├── app.yaml              # Cloud Run configuration
├── templates/
│   ├── setup.html        # Auction setup page
│   └── auction.html      # Live auction dashboard
└── static/               # Team logos and assets
```

## Usage

1. **Setup**: Enter player names, point values, number of teams, and budget
2. **Auction**: Select players and bid; system recommends optimal bid price
3. **Monitor**: Track team standings, budget usage, and pick history in real-time
