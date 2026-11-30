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

REQUIRED_ENV_VARS = (
    'PRACTICUM_TOKEN',
    'VK_TOKEN',
    'VK_USER_ID',
)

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
    """Проверяет доступность переменных окружения.

    Возвращает True, если все переменные заданы,
    иначе логирует отсутствующие и возвращает False.
    """
    missing_token = [name for name in REQUIRED_ENV_VARS if not os.getenv(name)]
    if missing_token:
        logging.critical(
            'Отсутствуют обязательные переменные окружения: %s',
            ', '.join(missing_token),
        )
        return False
    return True


def send_message(vk, message):
    """Отправляет сообщение в VK пользователю из VK_USER_ID."""
    try:
        vk.messages.send(
            user_id=int(VK_USER_ID),
            message=message,
            random_id=random.randint(0, 100000),
        )
    except Exception as error:
        logging.error('Не удалось отправить сообщение в VK: %s', error)
        raise


def get_api_answer(timestamp):
    """Запрашивает актуальный статус домашней работы."""
    params = {'from_date': timestamp}
    try:
        response = requests.get(
            ENDPOINT,
            headers=HEADERS,
            params=params,
            timeout=REQUEST_TIMEOUT
        )
    except requests.RequestException as error:
        raise Exception(f'Ошибка при запросе к {ENDPOINT}: {error}') from error

    if response.status_code == HTTPStatus.BAD_REQUEST:
        raise Exception(
            f'Ошибка 400: Неверный параметр запроса (from_date).'
            f'Ответ API: {response.text}'
        )
    if response.status_code == HTTPStatus.UNAUTHORIZED:
        raise Exception(
            f'Ошибка 401: Неверный PRACTICUM_TOKEN'
            f'Ответ API: {response.text}'
        )
    if response.status_code != HTTPStatus.OK:
        raise Exception(
            f'Ошибка. Код {response.status_code}:'
            f'Ответ API: {response.text}'
        )

    try:
        return response.json()
    except ValueError as error:
        raise Exception(
            f'Ответ API не является JSON: {response.text}'
        ) from error


def check_response(response):
    """Проверяет ответ API на соответствие документации."""
    if not isinstance(response, dict):
        raise TypeError('Ответ не является словарём.')
    elif 'homeworks' not in response:
        raise KeyError('В ответе отсутствует ключ "homeworks".')

    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        raise TypeError('Значение ключа "homeworks" должно быть списком.')
    return homeworks


def parse_status(homework):
    """Извлекает информацию о статусе из ответа API."""
    homework_name = homework['homework_name']
    status = homework['status']
    verdict = HOMEWORK_VERDICTS[status]
    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(levelname)s - %(message)s',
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

            if not homeworks:
                send_message(vk, 'На данный момент новых работ нет.')
            else:
                for homeworks in homeworks:
                    message = parse_status(homeworks)
                    send_message(vk, message)

        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logging.error(message)
            time.sleep(RETRY_PERIOD)
            continue

        timestamp = answer.get('current_date', timestamp)
        time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
