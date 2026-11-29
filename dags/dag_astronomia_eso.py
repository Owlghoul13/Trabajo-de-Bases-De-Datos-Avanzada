from datetime import datetime, timedelta
import os
from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

# Detecta automáticamente la raíz del repositorio sin importar dónde se ejecute
RUTA_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

default_args = {
    "owner": "matias_felipe",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
}

def verificar_catalogo():
    ruta_json = os.path.join(RUTA_REPO, "catalogo_observaciones.json")
    if not os.path.exists(ruta_json):
        raise FileNotFoundError(f"No se encontró {ruta_json}")
    print(f"Catálogo verificado exitosamente en: {ruta_json}")

with DAG(
    dag_id="pipeline_astronomico_eso_xshooter",
    default_args=default_args,
    description="Orquestación automatizada de ETL Spark, vectorización TF-IDF/LSI y carga en MongoDB",
    schedule_interval="@daily",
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
        bash_command=f"cd {RUTA_REPO} && python spark_etl.py",
    )

    t3_validar_motor = BashOperator(
        task_id="validar_motor_busqueda",
        bash_command=f"cd {RUTA_REPO} && python -c \"from buscador import MotorBusqueda; print('Motor operativo')\"",
    )

    t1_verificar >> t2_etl_spark >> t3_validar_motor