import json
import logging
import os
import random
import sys
import time
from http import HTTPStatus

import requests
import vk_api
from dotenv import load_dotenv
from vk_api.exceptions import VkApiError

load_dotenv()


logger = logging.getLogger(__name__)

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


class CurrentDateError(Exception):
    """Предупреждение об ошибке в current_date."""


def notify_error(vk, error, last_error):
    """Отправляет ошибку в VK, если её тип отличается от предыдущей.

    Возвращает идентификатор ошибки(тип и сообщение), который нужно 
    запомнить как последний.
    """
    error_id = (type(error).__name__, str(error))
    if error_id != last_error:
        try:
            send_message(vk, f'Сбой в работе программы: {error}')
        except VkApiError as send_error:
            logger.error(
                f'Не удалось отправить сообщение об ошибке в VK: '
                f'{send_error}'
            )
        return error_id
    return last_error


def check_tokens():
    """Проверяет доступность обязательных переменных окружения.
    Returns:
        True, если все переменные заданы, иначе False.
    """
    required_tokens = ('PRACTICUM_TOKEN', 'VK_TOKEN', 'VK_USER_ID')
    missing_token = [
        name for name in required_tokens if not globals().get(name)
    ]
    if missing_token:
        logger.critical(
            f'Отсутствуют обязательные переменные окружения: '
            f'{", ".join(missing_token)}'
        )
    return not missing_token


def send_message(vk, message):
    """Отправляет сообщение в VK пользователю из VK_USER_ID.
    Args:
        vk: Экземпляр VK API(результат vk_session.get_api()).
        message: Текст сообщения для отправки.
    Raises:
        ApiError: Если VK API вернул ошибку при отправке.
    """
    vk.messages.send(
        user_id=int(VK_USER_ID),
        message=message,
        random_id=random.randint(0, 100000),
    )
    logger.debug(f'Сообщение отправлено в VK: {message}')


def get_api_answer(timestamp):
    """Запрашивает актуальный статус домашней работы.
    Args:
        timestamp: Временная метка (Unix time), с которой начинать выборку.
    Returns:
        Ответ API, приведённый из JSON к типам данным Python.
    Raises:
        RuntimeError: Если запрос не удался по сети.
        requests.HTTPError: Если код ответа не 200.
        ValueError: Если ответ API не является валидным JSON.
    """
    params = {'from_date': timestamp}
    try:
        response = requests.get(
            ENDPOINT,
            headers=HEADERS,
            params=params,
            timeout=REQUEST_TIMEOUT
        )
        if response.status_code != HTTPStatus.OK:
            raise requests.HTTPError(
                f'Ошибка. Код {response.status_code}: '
                f'Ответ API: {response.text}'
            )
        return response.json()
    except requests.RequestException as error:
        raise RuntimeError(
            f'Не удалось получить ответ от {ENDPOINT}: {error}'
        ) from error
    except json.JSONDecodeError as error:
        raise ValueError(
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
        raise TypeError('Ответ не является словарём.')

    if 'homeworks' not in response:
        raise KeyError('В ответе отсутствует ключ "homeworks".')

    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        raise TypeError('Значение ключа "homeworks" должно быть списком.')

    current_date = response.get('current_date')
    if not isinstance(current_date, int):
        raise CurrentDateError(
            f'Значение ключа "current_date" должно быть целым числом: '
            f'{current_date!r}'
        )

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
            raise KeyError(f'В работе отсутствует ключ "{key}".')

    homework_name = homework['homework_name']
    status = homework['status']

    if status not in HOMEWORK_VERDICTS:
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
    last_error = None

    while True:
        try:
            answer = get_api_answer(timestamp)
            homeworks = check_response(answer)
            timestamp = answer.get('current_date', timestamp)

            if not homeworks:
                logger.debug('На данный момент новых работ нет.')
            else:
                homework = homeworks[-1]
                message = parse_status(homework)
                logger.debug(f'Отправляю сообщение о статусе: {message}')
                send_message(vk, message)

            last_error = None

        except CurrentDateError as error:
            logger.error(error)
        except VkApiError as error:
            logger.error(f'Ошибка VK API: {error}')
            last_error = notify_error(vk, error, last_error)
        except (KeyError, TypeError, ValueError) as error:
            logger.error(f'Некорректные данные: {error}')
            last_error = notify_error(vk, error, last_error)
        except (requests.HTTPError, RuntimeError) as error:
            logger.error(f'Ошибка API: {error}')
            last_error = notify_error(vk, error, last_error)
        except Exception as error:
            logger.error(f'Сбой в работе программы: {error}')
            last_error = notify_error(vk, error, last_error)

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
