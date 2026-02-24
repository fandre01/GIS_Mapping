# Haiti Tourism GIS Mapping (Beginner Project)

This is a simple project using:
- Python
- pandas
- SQLite (SQL database)
- HTML + CSS

It shows:
- More Haiti cities (expanded list)
- More fun places to visit (expanded sample list)
- Hotels, hospitals, and churches in each listed city (sample amenity layer)
- Safety alerts (areas to avoid or use caution)
- City filter on map
- Safety-first route estimate that avoids areas near safety alerts
- Red line for the safest route (from selected start city to safest reachable city)
- Map view locked to Haiti area for easier use

## 1) Create virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

## 2) Install packages

```powershell
pip install -r requirements.txt
```

## 3) Build database from CSV files

```powershell
python init_db.py
```

This creates `haiti_tourism.db`.

## 4) Run app

```powershell
python app.py
```

Then open: `http://127.0.0.1:5000`

## 5) Run Streamlit app (for deployment)

```powershell
streamlit run streamlit_app.py
```

Then open: `http://localhost:8501`

## Quick command line (run full project)

Use these commands in **Windows PowerShell** from the project folder:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python init_db.py
python app.py
```

App URL: `http://127.0.0.1:5000`

Streamlit URL (local): `http://localhost:8501`

## Deploy on Streamlit Community Cloud

1. Push this project to GitHub.
2. Go to `https://share.streamlit.io` and sign in.
3. Click **New app** and select your repository.
4. Set **Main file path** to `streamlit_app.py`.
5. Deploy.

If `haiti_tourism.db` is not in the repo, the app auto-creates it from CSV files on first run.

## How to use new features

1. **Filter map by city**
   - Use the dropdown **Filter map by city**
   - Choose `All cities` or a single city

2. **Calculate safety-first route**
   - Use the dropdown **Safety-first route from city**
   - Select a start city
   - You will see a list of routes that prioritize staying farther from safety alerts
   - A **red line** is drawn on the safest reachable route
   - Click **Clear route** to remove the route and empty the list

3. **Haiti-only map focus**
   - The map is constrained to Haiti bounds
   - This avoids accidentally navigating far away from Haiti

4. **Amenities and safety icons**
   - Hotels, hospitals, and churches are shown as separate marker colors
   - Safety alerts are shown with a warning marker icon for armed-person reports

> Note: This uses city-to-city straight-line network links with safety-aware penalties; it is not road driving distance.

## Project structure

```
GIS_Mapping/
├─ app.py
├─ init_db.py
├─ haiti_tourism.db (generated)
├─ requirements.txt
├─ data/
│  ├─ cities.csv
│  ├─ fun_places.csv
│  ├─ amenities.csv
│  └─ safety_alerts.csv
├─ static/
│  └─ style.css
└─ templates/
   └─ index.html
```

## How to improve later

- Replace sample amenity records with verified real records from official/open datasets
- Add filters (show only one city)
- Use real road network data to calculate true travel routes
- Add user login for admin updates
- Replace sample safety alerts with trusted official sources
