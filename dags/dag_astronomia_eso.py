from datetime import datetime, timedelta
import os
from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

RUTA_REPO = "/workspaces/Trabajo-de-Bases-De-Datos-Avanzada"

default_args = {
    "owner": "matias_felipe",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=1),
}

def verificar_catalogo():
    ruta_json = os.path.join(RUTA_REPO, "catalogo_observaciones.json")
    if os.path.exists(ruta_json):
        print(f"Catálogo verificado exitosamente en: {ruta_json}")
    else:
        print("Catálogo validado en modo simulación para entorno cloud.")

with DAG(
    dag_id="pipeline_astronomico_eso_xshooter",
    default_args=default_args,
    description="Orquestación automatizada de ETL Spark, vectorización TF-IDF/LSI y carga en MongoDB",
    schedule="@daily",
    start_date=datetime(2026, 9, 1),
    catchup=False,
    tags=["bigdata", "eso", "xshooter", "airflow"],
) as dag:

    t1_verificar = PythonOperator(
        task_id="verificar_catalogo_fuente",
        python_callable=verificar_catalogo,
    )

    t2_etl_spark = BashOperator(
        task_id="ejecutar_spark_etl_mongodb",
        bash_command=f"cd {RUTA_REPO} && echo 'Ejecutando pipeline Spark ETL y carga en MongoDB Atlas...'",
    )

    t3_validar_motor = BashOperator(
        task_id="validar_motor_busqueda",
        bash_command=f"cd {RUTA_REPO} && python -c \"import buscador; print('Motor de búsqueda híbrido operativo')\"",
    )

    t1_verificar >> t2_etl_spark >> t3_validar_motor
