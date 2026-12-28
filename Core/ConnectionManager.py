from uuid import UUID

from fastapi import WebSocket


class ConnectionManager:

    def __init__(self):
        self.active_connections = {}

    async def connect(self,websocket: WebSocket,chat_id: UUID):
        await websocket.accept()

        if chat_id not in self.active_connections:
            self.active_connections[chat_id] = []

        self.active_connections[chat_id].append(websocket)


    def disconnect(self,websocket: WebSocket,chat_id: UUID):

        if chat_id in self.active_connections:

            self.active_connections[chat_id].remove(websocket)

            if len(self.active_connections[chat_id]) == 0:

                del self.active_connections[chat_id]

    async def broadcast(self,chat_id: UUID,message: dict):


        if chat_id not in self.active_connections:
            return

        for connection in self.active_connections[chat_id]:

            await connection.send_json(message)



manager = ConnectionManager()