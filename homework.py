import logging
import os
import random
import sys
import time
from http import HTTPStatus

import requests
import vk_api
from dotenv import load_dotenv

load_dotenv()

PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('VK_TOKEN')
VK_USER_ID = os.getenv('VK_USER_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}
REQUEST_TIMEOUT = 30


HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}


def check_tokens():
    """Проверяет доступность обязательных переменных окружения.
    Returns:
        True, если все переменные заданы, иначе False.
    """
    tokens = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'VK_TOKEN': VK_TOKEN,
        'VK_USER_ID': VK_USER_ID,
    }
    missing_token = [name for name, value in tokens.items() if not value]
    if missing_token:
        logging.critical(
            'Отсутствуют обязательные переменные окружения: %s',
            ', '.join(missing_token),
        )
        return False
    return True


def send_message(vk, message):
    """Отправляет сообщение в VK пользователю из VK_USER_ID.
    Args:
        vk: Экземпляр VK API(результат vk_session.get_api()).
        message: Текст сообщения для отправки.
    Raises:
        Exception: Если отправка сообщения не удалась.
    """
    try:
        vk.messages.send(
            user_id=int(VK_USER_ID),
            message=message,
            random_id=random.randint(0, 100000),
        )
        logging.debug('Сообщение отправлено в VK: %s', message)
    except Exception as error:
        logging.error('Не удалось отправить сообщение в VK: %s', error)
        raise


def get_api_answer(timestamp):
    """Запрашивает актуальный статус домашней работы.
    Args:
        timestamp: Временная метка (Unix time), с которой начинать выборку.
    Returns:
        Ответ API, приведённый из JSON к типам данным Python.
    Raises:
        Exception: Если запрос не удался, код ответа не 200 или ответ
        не является валидным JSON.
    """
    params = {'from_date': timestamp}
    try:
        response = requests.get(
            ENDPOINT,
            headers=HEADERS,
            params=params,
            timeout=REQUEST_TIMEOUT
        )
    except requests.RequestException as error:
        logging.error('Эндпоинт %s недоступен: %s', ENDPOINT, error)
        raise Exception(f'Ошибка при запросе к {ENDPOINT}: {error}') from error

    if response.status_code == HTTPStatus.BAD_REQUEST:
        logging.error(
            'Эндпоинт %s вернул 400(неверный from_date): %s',
            ENDPOINT, response.text
        )
        raise Exception(
            f'Ошибка 400: Неверный параметр запроса (from_date). '
            f'Ответ API: {response.text}'
        )
    if response.status_code == HTTPStatus.UNAUTHORIZED:
        logging.error(
            'Эндпоинт %s вернул 401(неверный PRACTICUM_TOKEN): %s',
            ENDPOINT, response.text
        )
        raise Exception(
            f'Ошибка 401: Неверный PRACTICUM_TOKEN. '
            f'Ответ API: {response.text}'
        )
    if response.status_code != HTTPStatus.OK:
        logging.error(
            'Эндпоинт %s вернул неожиданный код %s: %s',
            ENDPOINT, response.status_code, response.text,
        )
        raise Exception(
            f'Ошибка. Код {response.status_code}: '
            f'Ответ API: {response.text}'
        )

    try:
        return response.json()
    except ValueError as error:
        raise Exception(
            f'Ответ API не является JSON: {response.text}'
        ) from error


def check_response(response):
    """Проверяет ответ API на соответствие документации.
    Args:
        response: Ответ API, приведённый к типам данным Python.
    Returns:
        Список домашних работ из ключа homeworks.
    Raises:
        TypeError: Если response не словарь или homeworks не список.
        KeyError: Если в ответе нет ключей homeworks или current_date.
    """
    if not isinstance(response, dict):
        logging.error('Ответ API не является словарём: %r', response)
        raise TypeError('Ответ не является словарём.')

    for key in ('homeworks', 'current_date'):
        if key not in response:
            logging.error(
                'В ответе API отсутствует ключ "%s": %r', key, response,
            )
            raise KeyError(f'В ответе отсутствует ключ "{key}".')

    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        logging.error(
            'Значение ключа "homeworks" должно быть списком: %r',
            homeworks,
        )
        raise TypeError('Значение ключа "homeworks" должно быть списком.')
    return homeworks


def parse_status(homework):
    """Извлекает информацию о статусе из ответа API, и подготавливает ответ.
    Args:
        homework: Один элемент из списка homeworks ответа API.
    Returns:
        Строка с вердиктом из HOMEWORK_VERDICTS для отправки в VK.
    Raises:
        KeyError: Если в homework нет ключей homework_name или status,
        либо статус отсутствует в HOMEWORK_VERDICTS.
    """
    for key in ('homework_name', 'status'):
        if key not in homework:
            logging.error(
                'В работе отсутствует ключ "%s". Элемент: %r',
                key, homework,
            )
            raise KeyError(f'В работе отсутствует ключ "{key}".')

    homework_name = homework['homework_name']
    status = homework['status']

    if status not in HOMEWORK_VERDICTS:
        logging.error(
            'Неизвестный статус работы "%s": %r', homework_name, status
        )
        raise KeyError(
            f'Неизвестный статус работы "{homework_name}": {status}'
        )

    verdict = HOMEWORK_VERDICTS[status]
    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[logging.StreamHandler(stream=sys.stdout)],
    )

    if not check_tokens():
        sys.exit('Программа остановлена: не заданы переменные окружения.')

    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    timestamp = int(time.time())

    while True:
        try:
            answer = get_api_answer(timestamp)
            homeworks = check_response(answer)
            timestamp = answer.get('current_date', timestamp)

            if not homeworks:
                logging.debug('На данный момент новых работ нет.')
            else:
                for homework in homeworks:
                    message = parse_status(homework)
                    logging.debug('Отправляю сообщение о статусе: %s', message)
                    send_message(vk, message)

        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logging.error(message)

        time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
