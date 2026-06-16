import os
import json
from utils import obter_data_atual, obter_json_s3, realizar_requisicao_api, salvar_e_enviar_s3, logger

def lambda_handler(event: dict, context: any) -> dict:
    """
    Função Lambda responsável pela extração de dados de estoque diários,
    iterando sobre uma lista de códigos de lojas cadastrada no S3.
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
        
    s3_key_lojas = "raw/lojas/codigos_lojas.json"
    
    # PASSO 1: Baixar a lista de lojas diretamente do S3 em memória
    try:
        cod_lojas = obter_json_s3(bucket=bucket_name, s3_key=s3_key_lojas)
        logger.info(f"Códigos de lojas obtidos com sucesso do S3: {cod_lojas}")
    except Exception as e:
        logger.error(f"Falha ao obter lista de lojas do S3: {e}")
        raise e
        
    # PASSO 2: Consultar estoque da API para cada loja cadastrada
    endpoint = f"{base_url.rstrip('/')}/estoque"
    estoque_completo = []
    
    logger.info("Iniciando requisições de estoque para as lojas do parceiro...")
    for codigo in cod_lojas:
        filtros = {
            "cod_loja": str(codigo),
            "only_disp": 1
        }
        
        try:
            dados_loja = realizar_requisicao_api(url=endpoint, headers=headers, params=filtros)
            
            if isinstance(dados_loja, list):
                estoque_completo.extend(dados_loja)
                logger.info(f"Estoque da loja {codigo} obtido com sucesso. Total acumulado: {len(estoque_completo)} registros.")
            else:
                logger.warning(f"Resposta inesperada para a loja {codigo}: {dados_loja}")
                
        except Exception as e:
            # Registra o erro de uma loja específica, mas não impede a execução das demais
            logger.warning(f"Erro na extração de estoque da loja {codigo}: {e}. Continuando com as demais lojas.")
            
    # PASSO 3: Consolidar estoque e salvar no S3
    data_atual = obter_data_atual()
    caminho_estoque_tmp = f"/tmp/estoque-{data_atual}.json"
    s3_key_destino = f"raw/estoque/estoque-{data_atual}.json"
    
    try:
        salvar_e_enviar_s3(
            dados=estoque_completo,
            bucket=bucket_name,
            s3_key=s3_key_destino,
            tmp_path=caminho_estoque_tmp
        )
    except Exception as e:
        logger.error(f"Falha crítica ao gravar ou enviar dados consolidados do estoque: {e}")
        raise e
        
    return {
        'statusCode': 200,
        'body': json.dumps(f"Sucesso! Estoque enviado para o S3. Total de registros: {len(estoque_completo)}")
    }
