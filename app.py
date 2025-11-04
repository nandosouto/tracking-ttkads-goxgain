import os
import hashlib
import time
import requests
from flask import Flask, request, jsonify
import logging
import uuid

# Configuração de logging mais detalhado
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# --- CONFIGURAÇÕES DO TIKTOK ADS ---
PIXEL_ID = os.environ.get('TIKTOK_PIXEL_ID', 'D455KVRC77U6O1UKP05G')
ACCESS_TOKEN = os.environ.get('TIKTOK_ACCESS_TOKEN', '46f44f8f0dab87c50329fa141a1358a60c169fde')
TIKTOK_API_URL = 'https://business-api.tiktok.com/open_api/v1.3/pixel/track/'

def hash_data(data):
    """Função para hashear os dados do usuário com SHA-256 (requisito do TikTok)."""
    if data is None or data == "":
        return None
    return hashlib.sha256(str(data).lower().strip().encode('utf-8')).hexdigest()

def send_event_to_tiktok(event_name, user_data, properties=None, context=None, event_time=None):
    """Monta e envia um evento para a API de Eventos do TikTok."""
    if not ACCESS_TOKEN:
        logger.error("ACCESS_TOKEN não configurado. Não é possível enviar eventos para o TikTok.")
        return None
    if not PIXEL_ID:
        logger.error("PIXEL_ID não configurado. Não é possível enviar eventos para o TikTok.")
        return None
    
    try:
        # Gera um event_id único
        event_id = str(uuid.uuid4())
        
        # Usa o timestamp do evento se fornecido, senão usa o tempo atual
        if event_time is None:
            event_time = int(time.time())
        else:
            # Se o timestamp vier em milissegundos, converte para segundos
            if event_time > 1e10:
                event_time = int(event_time / 1000)
            else:
                event_time = int(event_time)
        
        # Prepara o payload do evento
        event_payload = {
            'pixel_code': PIXEL_ID,
            'event': event_name,
            'event_id': event_id,
            'event_time': event_time,
            'context': context or {},
            'properties': properties or {},
            'user': user_data
        }
        
        # Headers necessários para a API do TikTok
        headers = {
            'Content-Type': 'application/json',
            'Access-Token': ACCESS_TOKEN
        }
        
        logger.info(f"Preparando para enviar evento '{event_name}' para o TikTok")
        logger.info(f"Payload do evento: {event_payload}")
        
        response = requests.post(TIKTOK_API_URL, headers=headers, json=event_payload)
        
        logger.info(f"Resposta da API do TikTok para {event_name}:")
        logger.info(f"Status Code: {response.status_code}")
        logger.info(f"Resposta: {response.text}")
        
        if response.status_code != 200:
            logger.error(f"Erro ao enviar evento para o TikTok. Status: {response.status_code}")
            logger.error(f"Detalhes do erro: {response.text}")
        else:
            logger.info(f"Evento '{event_name}' enviado com sucesso para o TikTok")
        
        return response
        
    except Exception as e:
        logger.error(f"Erro ao enviar evento '{event_name}': {str(e)}")
        raise

def prepare_user_data(payload):
    """Prepara o objeto user_data para a API do TikTok, hasheando todas as informações."""
    user_data = {}
    
    try:
        # Extrai os dados do usuário do payload
        user = payload.get('user', {})
        if not user:
            logger.error("Dados do usuário não encontrados no payload")
            return None
        
        # Log detalhado para debug
        logger.info("Dados completos do payload:")
        logger.info(f"Payload: {payload}")
        
        # Extrai e hasheia os dados do usuário
        email = user.get("email")
        phone = user.get("phone")
        user_id = user.get("id")
        
        # Adiciona dados se disponíveis (hasheados)
        if email:
            user_data['email'] = hash_data(email)
        
        if phone:
            user_data['phone'] = hash_data(phone)
        
        if user_id:
            user_data['external_id'] = hash_data(str(user_id))
        
        # Verifica se temos pelo menos um identificador
        if not user_data:
            logger.error("Nenhum dado de identificação do usuário encontrado")
            return None
        
        return user_data
        
    except Exception as e:
        logger.error(f"Erro ao preparar dados do usuário: {e}")
        return None

def prepare_context(payload):
    """Prepara o contexto do evento (IP, user_agent, etc.)."""
    context = {}
    
    ip = payload.get('ip')
    if ip:
        context['ip'] = ip
    
    # User agent padrão se não fornecido
    context['user_agent'] = request.headers.get('User-Agent', 'TikTok-Webhook-Tracker/1.0')
    
    return context

# Inicializa a aplicação Flask
app = Flask(__name__)

@app.route('/webhook', methods=['POST'])
def tiktok_webhook():
    """Endpoint principal que recebe os dados da casa de apostas."""
    payload = request.get_json()
    
    # Log do payload recebido para debug
    logger.info(f"Payload recebido: {payload}")
    
    if not payload:
        logger.error("Requisição inválida, JSON esperado.")
        return jsonify({"error": "Requisição inválida, JSON esperado."}), 400
    
    # Verificar se event está presente
    event_type = payload.get('event')
    if not event_type:
        logger.error("O campo 'event' é obrigatório.")
        return jsonify({"error": "O campo 'event' é obrigatório."}), 400
    
    logger.info(f"Processando evento: {event_type}")
    
    # Prepara os dados do usuário (hasheados)
    user_data = prepare_user_data(payload)
    if not user_data:
        logger.error("Dados de usuário insuficientes para rastreamento.")
        return jsonify({"error": "Dados de usuário insuficientes para rastreamento."}), 400
    
    # Prepara o contexto (IP, user_agent)
    context = prepare_context(payload)
    
    # Lógica para disparar eventos com base no event_type
    try:
        # Evento de Cadastro (Register)
        if event_type == 'register':
            user_info = payload.get('user', {})
            
            logger.info(f"Processando register para usuário ID: {user_info.get('id')}")
            
            properties = {
                'status': 'success',
                'content_type': 'registration',
                'content_name': 'User Registration',
                'value': 0,
                'currency': 'BRL'
            }
            
            # Usa o timestamp do payload se disponível
            event_timestamp = payload.get('time')
            send_event_to_tiktok('CompleteRegistration', user_data, properties, context, event_timestamp)
            logger.info("Evento 'CompleteRegistration' enviado para o TikTok")
            
            # Também envia ViewContent para melhorar o funil
            view_properties = {
                'content_type': 'registration_page',
                'content_name': 'Registration Success',
                'value': 0,
                'currency': 'BRL'
            }
            send_event_to_tiktok('ViewContent', user_data, view_properties, context, event_timestamp)
            logger.info("Evento 'ViewContent' enviado para o TikTok")
        
        # Evento de Login
        elif event_type == 'login':
            user_info = payload.get('user', {})
            
            logger.info(f"Processando login para usuário ID: {user_info.get('id')}")
            
            properties = {
                'content_type': 'login',
                'content_name': 'User Login',
                'value': 0,
                'currency': 'BRL'
            }
            
            event_timestamp = payload.get('time')
            send_event_to_tiktok('ViewContent', user_data, properties, context, event_timestamp)
            logger.info("Evento 'ViewContent' enviado para o TikTok")
        
        # Evento de Criação de Depósito
        elif event_type == 'deposit_created':
            amount = payload.get('amount')
            currency = payload.get('currency', 'BRL')
            internal_id = payload.get('internal_id')
            external_id = payload.get('external_id')
            
            if not amount:
                raise ValueError("Valor do depósito ausente ou inválido")
            
            logger.info(f"Processando deposit_created - Amount: {amount}, Currency: {currency}")
            
            # AddToCart - usuário adicionou depósito ao carrinho
            add_to_cart_properties = {
                'value': float(amount),
                'currency': currency,
                'content_id': str(internal_id or external_id or ''),
                'content_type': 'deposit',
                'content_name': 'Deposit Created',
                'num_items': 1,
                'status': 'pending'
            }
            
            event_timestamp = payload.get('time')
            send_event_to_tiktok('AddToCart', user_data, add_to_cart_properties, context, event_timestamp)
            logger.info("Evento 'AddToCart' enviado para o TikTok")
            
            # InitiateCheckout - usuário iniciou o processo de checkout
            checkout_properties = {
                'value': float(amount),
                'currency': currency,
                'content_id': str(internal_id or external_id or ''),
                'content_type': 'deposit',
                'content_name': 'Deposit Checkout'
            }
            
            send_event_to_tiktok('InitiateCheckout', user_data, checkout_properties, context, event_timestamp)
            logger.info("Evento 'InitiateCheckout' enviado para o TikTok")
        
        # Evento de Pagamento de Depósito
        elif event_type == 'deposit_paid':
            amount = payload.get('amount')
            currency = payload.get('currency', 'BRL')
            internal_id = payload.get('internal_id')
            external_id = payload.get('external_id')
            paid_deposits_count = payload.get('paid_deposits_count', 1)
            
            if not amount:
                raise ValueError("Valor do depósito ausente ou inválido")
            
            logger.info(f"Processando deposit_paid - Amount: {amount}, Currency: {currency}")
            
            # PlaceAnOrder - depósito foi criado/confirmado
            place_order_properties = {
                'value': float(amount),
                'currency': currency,
                'content_id': str(internal_id or external_id or ''),
                'content_type': 'deposit',
                'content_name': 'Deposit Order'
            }
            
            event_timestamp = payload.get('time')
            send_event_to_tiktok('PlaceAnOrder', user_data, place_order_properties, context, event_timestamp)
            logger.info("Evento 'PlaceAnOrder' enviado para o TikTok")
            
            # Purchase - depósito foi pago (evento principal de conversão)
            purchase_properties = {
                'value': float(amount),
                'currency': currency,
                'content_id': str(internal_id or external_id or ''),
                'content_type': 'deposit',
                'content_name': 'Deposit Payment',
                'price': float(amount)
            }
            
            # Adiciona informação se é primeiro depósito
            is_first_deposit = paid_deposits_count == 1
            
            # Purchase - depósito foi pago (evento principal de conversão)
            send_event_to_tiktok('Purchase', user_data, purchase_properties, context, event_timestamp)
            logger.info("Evento 'Purchase' enviado para o TikTok")
            
            # Evento personalizado para primeiro depósito
            if is_first_deposit:
                logger.info("Primeiro depósito detectado! Enviando evento personalizado FirstDeposit")
                
                first_deposit_properties = {
                    'value': float(amount),
                    'currency': currency,
                    'content_id': str(internal_id or external_id or ''),
                    'content_type': 'first_deposit',
                    'content_name': 'First Deposit Payment',
                    'price': float(amount),
                    'status': 'completed',
                    'deposit_count': 1,
                    'is_first_deposit': True
                }
                
                # Envia evento personalizado FirstDeposit
                send_event_to_tiktok('FirstDeposit', user_data, first_deposit_properties, context, event_timestamp)
                logger.info("Evento personalizado 'FirstDeposit' enviado para o TikTok")
        
        # Evento de Depósito Expirado
        elif event_type == 'deposit_expired':
            amount = payload.get('amount')
            currency = payload.get('currency', 'BRL')
            
            logger.info(f"Processando deposit_expired - Amount: {amount}, Currency: {currency}")
            
            # Não envia evento específico para o TikTok, apenas log
            logger.info("Depósito expirado - nenhum evento enviado ao TikTok")
        
        # Evento de Criação de Saque
        elif event_type == 'withdraw_created':
            amount = payload.get('amount')
            currency = payload.get('currency', 'BRL')
            
            if not amount:
                raise ValueError("Valor do saque ausente ou inválido")
            
            logger.info(f"Processando withdraw_created - Amount: {amount}, Currency: {currency}")
            
            # InitiateCheckout - usuário iniciou processo de saque
            checkout_properties = {
                'value': float(amount),
                'currency': currency,
                'content_type': 'withdrawal',
                'content_name': 'Withdrawal Request'
            }
            
            event_timestamp = payload.get('time')
            send_event_to_tiktok('InitiateCheckout', user_data, checkout_properties, context, event_timestamp)
            logger.info("Evento 'InitiateCheckout' enviado para o TikTok")
        
        # Evento de Pagamento de Saque
        elif event_type == 'withdraw_paid':
            amount = payload.get('amount')
            currency = payload.get('currency', 'BRL')
            
            if not amount:
                raise ValueError("Valor do saque ausente ou inválido")
            
            logger.info(f"Processando withdraw_paid - Amount: {amount}, Currency: {currency}")
            
            # PlaceAnOrder - saque foi confirmado
            place_order_properties = {
                'value': float(amount),
                'currency': currency,
                'content_type': 'withdrawal',
                'content_name': 'Withdrawal Completed'
            }
            
            event_timestamp = payload.get('time')
            send_event_to_tiktok('PlaceAnOrder', user_data, place_order_properties, context, event_timestamp)
            logger.info("Evento 'PlaceAnOrder' enviado para o TikTok")
        
        else:
            logger.warning(f"Tipo de evento não reconhecido: {event_type}")
            return jsonify({"error": f"Tipo de evento não reconhecido: {event_type}"}), 400
        
        logger.info(f"Eventos para '{event_type}' processados com sucesso.")
        return jsonify({"status": "success", "message": f"Eventos para '{event_type}' processados."}), 200
    
    except ValueError as ve:
        logger.error(f"Erro de validação de dados para evento {event_type}: {ve}")
        return jsonify({"error": f"Erro de validação de dados: {ve}"}), 400
    except Exception as e:
        logger.error(f"Erro inesperado ao processar evento {event_type}: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({"error": f"Erro interno do servidor: {e}"}), 500

@app.route('/health', methods=['GET'])
def health_check():
    """Endpoint para verificar se o serviço está funcionando."""
    return jsonify({
        "status": "healthy",
        "service": "TikTok Ads Tracking Webhook",
        "pixel_id": PIXEL_ID
    }), 200

if __name__ == '__main__':
    app.run(debug=False, port=8080, host='0.0.0.0')

