# Smart Bike Demand System

A secure smart bike sharing demand forecasting and redistribution system.

## Team Members

- Imtiaj Ahmad — 2207092
- Yasar Wajih — 2207064

## Main Features

- Demand Prediction
- Station-wise Demand Prediction
- Peak Hour Detection
- Shortage Detection
- Surplus Detection
- Redistribution Recommendation
- Distance-aware Redistribution
- Model Monitoring
- Secure Dashboard

## To run this project

### Backend:

```powershell
D:
cd Smart-Bike-Demand-System\backend
.\venv\Scripts\activate
python -m uvicorn app.main:app --reload
```

### Frontend:

```powershell
D:
cd Smart-Bike-Demand-System\vite
npm run dev
```

### ML model evaluation

From the project root, install the ML requirements and run the training/evaluation
pipeline to regenerate the holdout metrics, graph images, and standalone report:

```powershell
python -m pip install -r ml_engine/requirements.txt
python -m ml_engine.main
```

Open `ml_engine/reports/model_report.html` in any browser. The report embeds its
charts, so it works offline and does not need a local web server. Individual PNG
charts are saved in `ml_engine/reports/figures/`; `model_comparison.md` and
`model_comparison.json` contain the same run's metric results.

## Project Gantt Chart

The proposed 13-week project schedule is generated with Matplotlib. The timeline
uses relative weeks because no approved calendar dates are defined in the
repository. Regenerate the chart from the project root with:

```powershell
python project_management\generate_gantt_chart.py
```

The generated chart is saved as `project_management/project_gantt_chart.png`.

## DNN Architecture Diagram

Generate a Matplotlib diagram of the trained DNN in `ml_engine/models_saved/dnn.keras`:

```powershell
python ml_engine\generate_dnn_architecture.py
```

The diagram is saved as `ml_engine/reports/figures/dnn_architecture.png`.
It reads layer sizes from the saved Keras model, draws representative neurons,
and uses vertical dotted lines to indicate omitted neurons.