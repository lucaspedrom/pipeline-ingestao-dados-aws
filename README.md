# Pipeline Serverless de Ingestão de Dados - AWS S3 Data Lake

Este repositório apresenta um pipeline de dados corporativo, projetado sob a estrutura da arquitetura serverless na AWS. O pipeline automatiza a extração diária de dados operacionais (vendas, estoque, pagamentos e detalhes de vendas) a partir de APIs de parceiros e consolida as informações em formato bruto (Raw Zone) dentro de um Data Lake no AWS S3.

O provisionamento da infraestrutura é totalmente gerenciado como código utilizando o **AWS SAM (Serverless Application Model)**.

---

## 🏗️ Arquitetura do Pipeline

O pipeline foi desenhado para ser resiliente, escalável e de baixo custo operacional, utilizando apenas serviços gerenciados da AWS.

```mermaid
graph LR
    subgraph ext["ERP"]
        API["API"]
    end

    subgraph aws_cloud["AWS Cloud (Região us-east-1)"]
        direction LR
        
        EB["EventBridge Scheduler<br>(Cron Diário)"]
        
        subgraph lambdas["Funções Lambda (Python 3.12)"]
            L1["vendas.py"]
            L2["pagamentos_vendas.py"]
            L3["detalhes_vendas.py"]
            L4["estoque.py"]
            U["utils.py (Módulo Comum)"]
        end
        
        S3[("Amazon S3<br>(Data Lake Raw)")]
        
        subgraph monitoramento["Observabilidade"]
            CW["CloudWatch Alarms"]
            SNS["Tópico SNS<br>(Alertas)"]
        end
    end

    %% Conexões do Fluxo Principal
    EB -->|1. Dispara| lambdas
    lambdas <-->|2. Requisições HTTP| API
    lambdas -->|3. Upload JSON Bruto| S3
    L4 -.->|Lê codigos_lojas.json| S3
    
    %% Conexões de Observabilidade
    lambdas -->|Monitoramento| CW
    CW -->|Alerta em Falha| SNS
```

### Fluxo de Dados:
1. **Gatilho (EventBridge Scheduler):** Agendamentos do EventBridge Scheduler disparam as funções Lambda em horários específicos, com fuso horário padronizado (`America/Sao_Paulo`) e uma janela de tempo flexível de 10 minutos para distribuir a carga de requisições.
2. **Ingestão (AWS Lambda):** As funções Lambda executam requisições HTTP seguras às APIs de origem, recuperando os dados gerados no dia anterior (ou o status atual no caso do estoque).
3. **Persistência Temporária e Upload (S3):** O script grava os dados brutos de forma segura no `/tmp/` do ambiente de execução do Lambda e realiza o upload para o Bucket S3 respectivo. No final da execução (`finally`), realiza a limpeza dos arquivos locais para manter o ambiente saudável.
4. **Alinhamento do Estoque:** O script de estoque recupera do S3 a lista de lojas ativas (`raw/lojas/codigos_lojas.json`) dinamicamente, evitando hardcoding no código do Lambda.
5. **Observabilidade (CloudWatch & SNS):** Caso ocorra qualquer falha definitiva não tratada em qualquer execução, alarmes dedicados do CloudWatch coletam a métrica e publicam mensagens em um Tópico SNS para notificar o time de engenharia.

---

## 🛠️ Justificativas Técnicas e Decisões de Arquitetura

### 1. Resiliência nas Conexões de API com `urllib3`
Integrações com APIs externas de parceiros estão sujeitas a instabilidades de rede e timeouts.
- **Retry Exponencial:** Foi utilizado o `urllib3.util.Retry` nativo com fator de multiplicação (`backoff_factor`) e monitoramento dos status de erro HTTP comuns (`500`, `502`, `503`, `504`).
- **Resiliência:** Essa abordagem previne falhas causadas por sobrecarga temporária do servidor ou lentidão momentânea na rede sem que o pipeline precise quebrar e gerar alertas falsos positivos.

### 2. Organização e Particionamento do Data Lake (S3)
A estruturação correta da Raw Zone no S3 facilita queries analíticas futuras usando ferramentas como AWS Athena e AWS Glue.
- Os arquivos são depositados seguindo a taxonomia: `raw/<dataset>/<dataset>-YYYY-MM-DD.json`.
- A separação por dataset em prefixos isolados permite o particionamento direto e otimiza a performance de varredura e os custos de processamento (reduzindo quantidade de dados escaneados por consultas SQL).

### 3. Código Modularizado (`src/utils.py`)
- Em vez de duplicar a lógica de requisições, logging e uploads em todas as funções Lambda, as funções comuns foram abstraídas em um módulo utilitário centralizado (`src/utils.py`).
- Isso simplifica os testes unitários, garante que as boas práticas de desenvolvimento de software (DRY - Don't Repeat Yourself) sejam aplicadas e facilita a manutenção do pipeline.

### 4. Segurança de Credenciais e Zero Hardcoding
- **Parâmetros e Variáveis de Ambiente:** Nenhuma chave de API, ID de cliente ou endpoint foi deixada fixa no código fonte. Todas as informações sensíveis são obtidas dinamicamente via variáveis de ambiente da AWS Lambda.
- **AWS SAM:** O template do SAM declara parâmetros criptografados e mascara logs de deploys sensíveis (via `NoEcho: true` para segredos de API).

---

## ⚙️ Configuração do Ambiente e Execução Local

### Pré-requisitos
- Python 3.12 instalado localmente.
- Docker instalado (se desejar testar os Lambdas localmente com o SAM CLI).
- **AWS CLI** instalado e configurado (`aws configure` com credenciais de acesso válidas).
- **AWS SAM CLI** instalado e configurado.


### 1. Configuração do Arquivo `.env`
Para realizar testes ou execuções locais de validação, crie uma cópia do arquivo `.env.example` e preencha as credenciais da API:
```bash
cp .env.example .env
```
O arquivo `.gitignore` já está configurado para não subir o arquivo `.env` para o Git, blindando as chaves.

### 2. Estrutura de Diretórios
- `src/`: Contém todo o código-fonte executado nas funções Lambda.
  - `src/handlers/`: Scripts individuais acionados pelas triggers da AWS.
  - `src/utils.py`: Funções utilitárias reutilizáveis.
  - `src/requirements.txt`: Dependências das funções.
- `infra/`: Contém os artefatos de Infraestrutura como Código (IaC).
  - `infra/template.yaml`: Especificação da arquitetura AWS SAM.

---

## 🚀 Implantação na AWS (Deploy com AWS SAM)

O deploy de toda a infraestrutura (S3, Lambdas, CloudWatch Alarms, SNS e EventBridge Scheduler) pode ser realizado com dois comandos rápidos usando o SAM CLI.

### Passo 1: Fazer o build dos recursos
Navegue até a raiz do projeto e execute:
```bash
sam build --template infra/template.yaml
```

### Passo 2: Implantar na conta AWS
Execute o comando interativo de deploy:
```bash
sam deploy --guided
```
O CLI solicitará os seguintes parâmetros essenciais (conforme configurados em `infra/template.yaml`):
- **Stack Name:** Nome da stack no CloudFormation (ex: `pipeline-ingestao-dados`).
- **AWS Region:** Região de destino (ex: `us-east-1`).
- **Environment:** Ambiente de deploy (`dev`, `staging` ou `prod`).
- **BucketName:** O prefixo do nome do bucket S3 desejado.
- **BaseUrl:** URL da API parceira.
- **ApiKey / ApiToken / ClienteId:** As credenciais de acesso fornecidas pelo parceiro.
- **NotificationEmail:** E-mail que receberá os alertas de erro.

O SAM cuidará de criar as roles IAM com privilégios mínimos de acesso, empacotar os arquivos de código-fonte, zipar as dependências declaradas e configurar os alarmes e triggers.

---

## ⚡ Configuração Pós-Deploy & Bootstrapping

Após a criação bem-sucedida da stack no AWS SAM, realize as seguintes ações para que o pipeline funcione corretamente:

### 1. Confirmar Assinatura do Alerta SNS (E-mail)
No momento em que a infraestrutura é criada, a AWS envia um e-mail de confirmação para o endereço configurado no parâmetro `NotificationEmail`.
* **Ação Necessária:** Acesse a caixa de entrada desse e-mail, localize a mensagem com o assunto `AWS Notification - Subscription Confirmation` e clique no link **Confirm subscription**.
* **Por que isso é necessário?** Sem essa confirmação, o status da inscrição permanecerá como `PendingConfirmation` e você não receberá os e-mails de alerta caso ocorram falhas definitivas nas execuções das Lambdas.

### 2. Carga Inicial de Lojas no S3 (Bootstrapping do Estoque)
A função Lambda de estoque depende de um arquivo JSON no S3 contendo os códigos das lojas a serem consultadas.
* O arquivo de exemplo com a estrutura necessária está localizado na pasta raiz em [bootstrap/codigos_lojas.json](file:///d:/Projetos/ignestao-dados-aws/bootstrap/codigos_lojas.json).
* **Ação Necessária:** Faça o upload do arquivo para o bucket criado no seguinte caminho (Key): `raw/lojas/codigos_lojas.json`.
* **Comando AWS CLI:**
  ```bash
  aws s3 cp bootstrap/codigos_lojas.json s3://<NOME_DO_SEU_BUCKET>-<AMBIENTE>/raw/lojas/codigos_lojas.json
  ```
  *(Substitua `<NOME_DO_SEU_BUCKET>-<AMBIENTE>` pelo nome real do bucket criado durante o deploy, por exemplo: `data-lake-raw-cliente-demonstracao-dev`)*

---

## ⚠️ Resolução de Problemas Comuns (Troubleshooting)

### Erro no Deploy por Colisão de Nome de Bucket S3
Ao rodar `sam deploy --guided`, se você mantiver o nome padrão do bucket (`data-lake-raw-cliente-demonstracao`), pode ocorrer um erro semelhante a:
> `An error occurred (BucketAlreadyExists) when calling the CreateBucket operation: The requested bucket name is not available.`

* **Por que ocorre?** Os nomes dos Buckets S3 na AWS são **globalmente únicos** (em todas as contas da AWS no mundo). Se o nome padrão já estiver em uso por outro usuário, a criação falhará.
* **Como solucionar:** Durante a execução interativa do `sam deploy --guided`, quando for solicitado o parâmetro `BucketName`, digite um prefixo exclusivo para você (ex: `meunome-ingestao-dados-aws`). O CloudFormation irá concatenar automaticamente o ambiente escolhido ao final, gerando algo como `meunome-ingestao-dados-aws-dev`.
