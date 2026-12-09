# ML Model Comparison & Performance Report

**Developer:** Imtiaj Ahmad (Roll: 2207092)

| Model             |     MAE |      MSE |     RMSE |   MAPE (%) |   R2_Score |
|:------------------|--------:|---------:|---------:|-----------:|-----------:|
| XGBoost           | 42.7316 |  4217.21 |  64.9401 |      33.49 |     0.9067 |
| DNN               | 48.5471 |  4660.64 |  68.2688 |      53.65 |     0.8969 |
| Random Forest     | 55.4361 |  7007.97 |  83.7136 |      27.07 |     0.845  |
| Linear Regression | 89.9688 | 14620.4  | 120.915  |     181.05 |     0.6766 |

*Best model ranked by lowest RMSE; higher R² is also better.*

Open [the standalone visual report](model_report.html) for prediction, residual, training-loss, and feature-gain charts.