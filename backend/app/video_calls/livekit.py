import asyncio
import uuid
from datetime import timedelta
from typing import TYPE_CHECKING

from livekit import api

from app.video_calls.base import VideoRecordingResult

if TYPE_CHECKING:
    from app.core.config import Settings


class LiveKitVideoCallGateway:
    provider = "livekit"

    def __init__(
        self,
        *,
        server_url: str,
        api_key: str,
        api_secret: str,
        token_ttl_minutes: int,
        storage_endpoint: str,
        storage_access_key: str,
        storage_secret_key: str,
        storage_bucket: str,
        storage_region: str,
        egress_stop_timeout_seconds: int,
    ) -> None:
        self.server_url = server_url.rstrip("/")
        self.api_url = self._api_url(self.server_url)
        self.api_key = api_key
        self.api_secret = api_secret
        self.token_ttl = timedelta(minutes=token_ttl_minutes)
        self.storage_endpoint = storage_endpoint
        self.storage_access_key = storage_access_key
        self.storage_secret_key = storage_secret_key
        self.storage_bucket = storage_bucket
        self.storage_region = storage_region
        self.egress_stop_timeout_seconds = egress_stop_timeout_seconds

    @classmethod
    def from_settings(cls, settings: "Settings") -> "LiveKitVideoCallGateway":
        return cls(
            server_url=settings.livekit_url,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret.get_secret_value(),
            token_ttl_minutes=settings.livekit_token_ttl_minutes,
            storage_endpoint=settings.livekit_egress_s3_endpoint,
            storage_access_key=settings.storage_access_key,
            storage_secret_key=settings.storage_secret_key,
            storage_bucket=settings.storage_bucket,
            storage_region=settings.storage_region,
            egress_stop_timeout_seconds=settings.livekit_egress_stop_timeout_seconds,
        )

    def room_name(self, lesson_id: uuid.UUID) -> str:
        return f"lesson-{lesson_id}"

    async def ensure_room(self, room_name: str) -> None:
        client = self._client()
        try:
            rooms = await client.room.list_rooms(api.ListRoomsRequest(names=[room_name]))
            if not rooms.rooms:
                await client.room.create_room(
                    api.CreateRoomRequest(
                        name=room_name,
                        empty_timeout=60 * 60,
                        departure_timeout=60,
                    )
                )
        finally:
            await client.aclose()

    async def start_recording(self, *, room_name: str, object_key: str) -> str:
        await self.ensure_room(room_name)
        client = self._client()
        try:
            info = await client.egress.start_room_composite_egress(
                api.RoomCompositeEgressRequest(
                    room_name=room_name,
                    layout="grid",
                    preset=api.EncodingOptionsPreset.H264_720P_30,
                    file_outputs=[
                        api.EncodedFileOutput(
                            file_type=api.EncodedFileType.MP4,
                            filepath=object_key,
                            disable_manifest=True,
                            s3=api.S3Upload(
                                access_key=self.storage_access_key,
                                secret=self.storage_secret_key,
                                region=self.storage_region,
                                endpoint=self.storage_endpoint,
                                bucket=self.storage_bucket,
                                force_path_style=True,
                            ),
                        )
                    ],
                )
            )
            return info.egress_id
        finally:
            await client.aclose()

    async def stop_recording(
        self, *, egress_id: str, object_key: str
    ) -> VideoRecordingResult:
        client = self._client()
        try:
            response = await client.egress.list_egress(
                api.ListEgressRequest(egress_id=egress_id)
            )
            if not response.items:
                raise RuntimeError("LiveKit recording not found")
            info = response.items[0]
            if info.status in {
                api.EgressStatus.EGRESS_STARTING,
                api.EgressStatus.EGRESS_ACTIVE,
            }:
                info = await client.egress.stop_egress(
                    api.StopEgressRequest(egress_id=egress_id)
                )
            deadline = asyncio.get_running_loop().time() + self.egress_stop_timeout_seconds
            while info.status in {
                api.EgressStatus.EGRESS_STARTING,
                api.EgressStatus.EGRESS_ACTIVE,
                api.EgressStatus.EGRESS_ENDING,
            }:
                if asyncio.get_running_loop().time() >= deadline:
                    raise RuntimeError("LiveKit recording did not finish before timeout")
                await asyncio.sleep(1)
                response = await client.egress.list_egress(
                    api.ListEgressRequest(egress_id=egress_id)
                )
                if not response.items:
                    raise RuntimeError("LiveKit recording disappeared before completion")
                info = response.items[0]
            if info.status != api.EgressStatus.EGRESS_COMPLETE:
                raise RuntimeError(
                    f"LiveKit recording failed: {info.error or info.details or info.status}"
                )
            if not info.file_results:
                raise RuntimeError("LiveKit recording completed without an output file")
            file_info = info.file_results[0]
            duration_seconds = (
                max(1, round(file_info.duration / 1_000_000_000))
                if file_info.duration > 0
                else None
            )
            return VideoRecordingResult(
                egress_id=info.egress_id,
                object_key=file_info.filename or object_key,
                size_bytes=file_info.size,
                duration_seconds=duration_seconds,
            )
        finally:
            await client.aclose()

    def _client(self) -> api.LiveKitAPI:
        return api.LiveKitAPI(
            url=self.api_url,
            api_key=self.api_key,
            api_secret=self.api_secret,
        )

    @staticmethod
    def _api_url(server_url: str) -> str:
        if server_url.startswith("wss://"):
            return f"https://{server_url.removeprefix('wss://')}"
        if server_url.startswith("ws://"):
            return f"http://{server_url.removeprefix('ws://')}"
        return server_url

    def create_join_token(
        self,
        *,
        room_name: str,
        identity: str,
        display_name: str,
    ) -> str:
        return (
            api.AccessToken(self.api_key, self.api_secret)
            .with_identity(identity)
            .with_name(display_name)
            .with_grants(
                api.VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                )
            )
            .with_ttl(self.token_ttl)
            .to_jwt()
        )
