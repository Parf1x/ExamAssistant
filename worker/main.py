import asyncio
import json
import logging
import aio_pika
from rabbitmq.client import QUEUE_NAME
from config import settings
from database import documents as store


async def handle_message(message: aio_pika.IncomingMessage):
    async with message.process(requeue=True):
        payload = json.loads(message.body.decode("utf-8"))
        await store.record(payload, message.message_id)
        logging.info("Результат сохранён в MongoDB")


async def main():
    logging.basicConfig(level=logging.INFO)
    await store.create_indexes()
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=10)
        queue = await channel.declare_queue(QUEUE_NAME, durable=True)
        logging.info("Worker ожидает сообщения в очереди %s", QUEUE_NAME)
        await queue.consume(handle_message)
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        store.client.close()
