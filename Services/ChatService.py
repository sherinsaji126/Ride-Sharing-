from sqlalchemy.orm import Session
from Models import User,ChatParticipant,ChatMessage,ChatRoom
from uuid import UUID
from Schemas.ChatSchemas import RenameChat
from Schemas.MessageSchemas import SendMessageRequest
from fastapi import HTTPException,WebSocketDisconnect,WebSocket
from Core import manager 



class ChatService:

    @staticmethod
    def send_message(db: Session,current_user: User,chat_id: UUID,message_details: SendMessageRequest):

        participant = (db.query(ChatParticipant).filter(ChatParticipant.chat_id == chat_id,
                    ChatParticipant.user_id == current_user.user_id).first())

        if not participant:
            raise HTTPException(status_code=403,detail="Access denied")

        message = ChatMessage(chat_id=chat_id,sender_id=current_user.user_id,message=message_details.message)

        db.add(message)
        db.commit()
        db.refresh(message)

        return {
            "message_id": message.message_id,
            "message": "Message sent"
        }

    @staticmethod
    def get_messages(db: Session,current_user: User,chat_id: UUID):

        participant = (db.query(ChatParticipant).filter(ChatParticipant.chat_id == chat_id,
                    ChatParticipant.user_id == current_user.user_id).first())

        if not participant:
            raise HTTPException(status_code=403,detail="Access denied")

        messages = (db.query(ChatMessage,User.username)
            .join(User,User.user_id == ChatMessage.sender_id)
            .filter(ChatMessage.chat_id == chat_id)
            .order_by(ChatMessage.created_at.asc())
            .all()
        )

        return [
            {
                "message_id": message.message_id,
                "sender": username,
                "message": message.message,
                "created_at": message.created_at
            }
            for message, username in messages
        ]

    @staticmethod
    def get_my_chats(db: Session,current_user: User):

        chats = (
            db.query(ChatRoom)
            .join(ChatParticipant,ChatParticipant.chat_id == ChatRoom.group_id)
            .filter(ChatParticipant.user_id == current_user.user_id)
            .all()
        )

        return [
            {
                "chat_id": chat.group_id,
                "group_name": chat.group_name
            }
            for chat in chats
        ]


    @staticmethod
    def save_message(db: Session,chat_id: UUID,sender_id: UUID,message_text: str):

        message = ChatMessage(chat_id=chat_id,sender_id=sender_id,message=message_text)

        db.add(message)

        db.commit()

        db.refresh(message)

        return message


    @staticmethod
    async def websocket_chat(websocket: WebSocket, chat_id: UUID, user_id: UUID, db: Session):

        participant = db.query(ChatParticipant).filter(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == user_id
        ).first()

        if not participant:
            await websocket.close(code=1008)
            return

        await manager.connect(websocket, chat_id)

        try:
            while True:

                data = await websocket.receive_json()

                message_text = data.get("message")

                if not message_text:
                    continue
                
                saved_message = ChatService.save_message(
                    db=db,
                    chat_id=chat_id,
                    sender_id=user_id,
                    message_text=data["message"]
                )

                await manager.broadcast(
                    chat_id,
                    {
                        "message_id": str(saved_message.message_id),
                        "sender_id": str(user_id),
                        "message": saved_message.message,
                        "created_at": saved_message.created_at.isoformat()
                    }
                )

        except WebSocketDisconnect:
            print("WebSocket disconnected", flush=True)

        except Exception as e:
            print("Error:", repr(e), flush=True)
            import traceback
            traceback.print_exc()

        finally:
            manager.disconnect(websocket, chat_id)

    @staticmethod
    def get_chat_members(db: Session,chat_id,current_user: User):

        chat = db.query(ChatRoom).filter(ChatRoom.group_id == chat_id).first()

        if not chat:
            raise HTTPException(status_code=404,detail="Chat group not found")

        # Verify logged-in user belongs to the group
        membership = db.query(ChatParticipant).filter(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == current_user.user_id
        ).first()

        if not membership:
            raise HTTPException(status_code=403,detail="You are not a member of this group")

        # Retrieve all group members, including the owner
        members = (
            db.query(User)
            .join(
                ChatParticipant,
                User.user_id == ChatParticipant.user_id
            )
            .filter(
                ChatParticipant.chat_id == chat_id
            )
            .all()
        )

        return {
            "group_id": str(chat.group_id),
            "group_name": chat.group_name,
            "total_members": len(members),
            "members": [
                {
                    "user_id": str(member.user_id),
                    "username": member.username,
                    "is_owner": member.user_id == chat.owner_id
                }
                for member in members
            ]
        }

    @staticmethod
    def rename_chat(db: Session,chat_id,current_user: User,chat_details: RenameChat):

        chat = db.query(ChatRoom).filter(ChatRoom.group_id == chat_id).first()

        if not chat:
            raise HTTPException(
                status_code=404,
                detail="Chat group not found"
            )

        # Only the group owner can rename the group
        if chat.owner_id != current_user.user_id:
            raise HTTPException(
                status_code=403,
                detail="Only the group owner can rename the group"
            )

        new_name = chat_details.group_name.strip()

        if not new_name:
            raise HTTPException(
                status_code=422,
                detail="Group name cannot be empty"
            )

        chat.group_name = new_name

        db.commit()
        db.refresh(chat)

        return {
            "group_id": str(chat.group_id),
            "group_name": chat.group_name,
            "message": "Group renamed successfully"
        }