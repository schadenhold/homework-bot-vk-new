from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
import io
import json
import logging
import os
import random
import requests
import sys
import vk_api

from dotenv import load_dotenv
from pprint import pprint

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
            'Отсутствуют обязательные переменные окружения: %s'
            .join(missing_token),
        )
        return False
    return True


def send_message(vk, message):
    ...


def get_api_answer(timestamp):
    """Запрашивает актуальный статус домашней работы."""

    try:
        homework_status = requests.get(
            ENDPOINT,
            headers=HEADERS,
            params=timestamp
        )
        response = homework_status.json()
        return response
    except requests.RequestException as error:
        raise Exception(f'Ошибка при запросе к {ENDPOINT}')
    except response.status_code != 200:
        raise Exception(
            f'{ENDPOINT} код {response.status_code}:'
            f'{response.text}'
        )


def check_response(response):
    


def parse_status(homework):
    ...

    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""

    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(levelname)s - %(message)s',
    )

    if not check_tokens():
        sys.exit('Программа остановлена: не заданы переменные окружения.')

    # Создаем сессию для бота
    vk_session = ...
    vk = ...
    timestamp = int(time.time())

    ...

    while True:
        try:
            answer = get_api_answer(timestamp)
            ...

        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logging.error('Сбой в работе программы: {error}')
            time.sleep(RETRY_PERIOD)
            continue

        timestamp = answer.get('current_date', timestamp)
        time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
