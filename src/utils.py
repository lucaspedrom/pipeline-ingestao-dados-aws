import os
import json
import logging
from datetime import datetime, timedelta
import urllib3
from urllib3.util import Retry
import boto3

# Configuração de Logs
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ingestao_dados_aws")

def obter_data_ontem() -> str:
    """
    Retorna a data de ontem formatada em YYYY-MM-DD.
    """
    ontem = datetime.now() - timedelta(days=1)
    return ontem.strftime("%Y-%m-%d")

def obter_data_atual() -> str:
    """
    Retorna a data de hoje formatada em YYYY-MM-DD.
    """
    return datetime.now().strftime("%Y-%m-%d")

def realizar_requisicao_api(
    url: str,
    headers: dict,
    params: dict = None,
    total_retries: int = 3,
    backoff_factor: float = 2.0
) -> list | dict:
    """
    Realiza uma requisição HTTP GET usando urllib3 com retry exponencial automático.
    
    :param url: URL do endpoint a ser consultado
    :param headers: Cabeçalhos HTTP para a requisição
    :param params: Dicionário com parâmetros de query string (ex: filtros de data)
    :param total_retries: Número total de retentativas
    :param backoff_factor: Fator multiplicador de tempo de espera exponencial
    :return: Conteúdo retornado pela API decodificado como JSON
    """
    logger.info(f"Realizando requisição GET para o endpoint: {url}")
    
    retries = Retry(
        total=total_retries,
        backoff_factor=backoff_factor,
        status_forcelist=[500, 502, 503, 504]
    )
    http = urllib3.PoolManager(retries=retries)
    
    try:
        response = http.request(
            'GET',
            url,
            headers=headers,
            fields=params
        )
        
        if response.status != 200:
            raise Exception(f"API retornou status HTTP incorreto: {response.status}")
            
        dados = json.loads(response.data.decode('utf-8'))
        return dados
    except Exception as e:
        logger.error(f"Erro na requisição para a API ({url}): {e}")
        raise e

def salvar_e_enviar_s3(
    dados: list | dict,
    bucket: str,
    s3_key: str,
    tmp_path: str
) -> None:
    """
    Salva os dados localmente na pasta /tmp e realiza o upload para o S3,
    garantindo que o arquivo local seja removido mesmo em caso de erro.
    
    :param dados: Dados em formato JSON (lista ou dicionário)
    :param bucket: Nome do bucket S3 de destino
    :param s3_key: Caminho (key) de destino no bucket
    :param tmp_path: Caminho temporário local para a gravação física (ex: /tmp/arquivo.json)
    """
    s3_client = boto3.client('s3')
    try:
        logger.info(f"Salvando consolidado localmente em {tmp_path}...")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=4)
            
        logger.info(f"Enviando arquivo para s3://{bucket}/{s3_key}...")
        s3_client.upload_file(tmp_path, bucket, s3_key)
        logger.info("Upload de arquivo para o S3 concluído com sucesso!")
        
    except Exception as e:
        logger.error(f"Erro ao salvar ou enviar arquivo para o S3: {e}")
        raise e
        
    finally:
        # Garante a limpeza do arquivo temporário
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
            logger.debug(f"Arquivo temporário {tmp_path} removido.")

def obter_json_s3(bucket: str, s3_key: str) -> list | dict:
    """
    Lê um arquivo JSON diretamente do S3 em memória.
    
    :param bucket: Nome do bucket S3
    :param s3_key: Key do arquivo no S3
    :return: Conteúdo JSON parseado como lista ou dicionário
    """
    s3_client = boto3.client('s3')
    try:
        logger.info(f"Baixando arquivo s3://{bucket}/{s3_key} em memória...")
        response = s3_client.get_object(Bucket=bucket, Key=s3_key)
        dados = json.loads(response['Body'].read().decode('utf-8'))
        return dados
    except Exception as e:
        logger.error(f"Erro ao ler JSON de s3://{bucket}/{s3_key}: {e}")
        raise e
