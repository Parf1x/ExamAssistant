import asyncio
import json
import logging
import aio_pika
from sqlalchemy import select
from config import settings
from database.db import SessionFactory, engine
from database.models import Base, User, Attempt
from rabbitmq.client import QUEUE_NAME


async def handle_message(message: aio_pika.IncomingMessage):
    async with message.process(requeue=True):
        payload = json.loads(message.body.decode("utf-8"))
        async with SessionFactory() as session:
            user = await session.scalar(select(User).where(User.telegram_id == payload["telegram_id"]))
            if user is None:
                session.add(User(telegram_id=payload["telegram_id"]))
                await session.flush()
            session.add(Attempt(
                telegram_id=payload["telegram_id"],
                subject=payload["subject"],
                score=payload["score"],
                total=payload["total"],
                percentage=payload["percentage"],
            ))
            await session.commit()
        logging.info("Сохранён результат теста пользователя %s", payload["telegram_id"])


async def main():
    logging.basicConfig(level=logging.INFO)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=10)
        queue = await channel.declare_queue(QUEUE_NAME, durable=True)
        logging.info("Worker ожидает сообщения в очереди %s", QUEUE_NAME)
        await queue.consume(handle_message)
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
