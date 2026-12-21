from uuid import uuid4
import json
import aio_pika
from aio_pika import DeliveryMode, Message
from config import settings

QUEUE_NAME = "exam_results"


async def publish_result(payload: dict) -> None:
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    async with connection:
        channel = await connection.channel()
        await channel.declare_queue(QUEUE_NAME, durable=True)
        message = Message(
            message_id=str(uuid4()),
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json",
        )
        await channel.default_exchange.publish(message, routing_key=QUEUE_NAME)
