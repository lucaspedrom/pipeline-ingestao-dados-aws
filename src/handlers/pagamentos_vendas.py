import os
import json
from utils import obter_data_ontem, realizar_requisicao_api, salvar_e_enviar_s3, logger

def lambda_handler(event: dict, context: any) -> dict:
    """
    Função Lambda responsável pela extração diária de dados de pagamentos
    de vendas referentes ao dia anterior.
    """
    bucket_name = os.environ.get("BUCKET_NAME", "cliente")
    base_url = os.environ.get("BASE_URL")
    
    headers = {
        "x_api_key": os.environ.get("X_API_KEY"),
        "x_api_token": os.environ.get("X_API_TOKEN"),
        "x_cliente_id": os.environ.get("X_CLIENTE_ID")
    }
    
    if not base_url:
        raise ValueError("A variável de ambiente BASE_URL não está configurada.")
        
    data_ontem = obter_data_ontem()
    logger.info(f"Iniciando execução para extração de pagamentos de vendas da data: {data_ontem}")
    
    try:
        endpoint = f"{base_url.rstrip('/')}/pagamentosVendas"
        filtros = {
            "date_start": data_ontem,
            "date_end": data_ontem
        }
        
        # Faz a requisição na API utilizando urllib3 com retry exponencial configurado em utils
        dados = realizar_requisicao_api(url=endpoint, headers=headers, params=filtros)
        logger.info(f"Pagamentos localizados: {len(dados)}")
        
        caminho_vendas_tmp = f"/tmp/pagamentos-vendas-{data_ontem}.json"
        s3_key_destino = f"raw/pagamentos-vendas/pagamentos-vendas-{data_ontem}.json"
        
        # Salva o arquivo local temporário e envia ao S3 com limpeza assegurada
        salvar_e_enviar_s3(
            dados=dados,
            bucket=bucket_name,
            s3_key=s3_key_destino,
            tmp_path=caminho_vendas_tmp
        )
        
    except Exception as e:
        logger.error(f"Falha crítica na extração de pagamentos do dia {data_ontem}: {e}")
        raise e
        
    return {
        'statusCode': 200,
        'body': json.dumps(f"Sucesso! Pagamentos de vendas do dia {data_ontem} consolidados e enviados ao S3.")
    }
