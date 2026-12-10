"""
$description Lithuanian live TV channels from LNK Group, including 2TV, BTV, Info TV, LNK and TV1.
$url go.lnk.lt
$type live
$region Lithuania
"""

from __future__ import annotations

import re
from textwrap import dedent

from streamlink.logger import getLogger
from streamlink.plugin import Plugin, PluginError, pluginmatcher
from streamlink.plugin.api import validate
from streamlink.stream.hls import HLSStream
from streamlink.utils.data import search_dict


log = getLogger(__name__)


@pluginmatcher(
    name="live",
    pattern=re.compile(r"https?://go\.lnk\.lt/live-tv/\S+/live-(?P<channel>.+?)/player"),
)
class LNK(Plugin):
    _URL_TOKEN = "https://go.lnk.lt/tiesiogiai"
    _URL_API_GQL = "https://prx.strm.tech/api/datalayer"

    def _gql(
        self,
        *,
        operation_name: str,
        variables: dict,
        query: str,
        headers: dict | None = None,
        token: str = "",
        schema: validate.Schema,
    ):
        headers = {**(headers or {})}
        if token:
            headers.update({"Authorization": f"Bearer {token}"})

        status, data = self.session.http.post(
            self._URL_API_GQL,
            headers=headers,
            json={
                "operationName": operation_name,
                "variables": variables,
                "query": dedent(query).strip(),
            },
            schema=validate.Schema(
                validate.parse_json(),
                validate.any(
                    validate.all(
                        {
                            "errors": [
                                validate.all(
                                    {
                                        validate.optional("code"): str,
                                        "message": str,
                                    },
                                    validate.union_get("code", "message"),
                                ),
                            ],
                        },
                        validate.get("errors"),
                        validate.get(0),
                        validate.transform(lambda error: ("error", error)),
                    ),
                    validate.all(
                        {
                            "data": schema,
                        },
                        validate.get("data"),
                        validate.transform(lambda result: ("success", result)),
                    ),
                ),
            ),
        )

        if status == "error":
            code, message = data
            raise PluginError(f"{message} ({code=})")

        return data

    def _gql_get_public_token_v1(self, tenant_id: str):
        # noinspection GraphQLUnresolvedReference
        return self._gql(
            operation_name="GetPublicTokenV1",
            variables={
                "tenantId": tenant_id,
            },
            # language=graphql
            query="""
                mutation GetPublicTokenV1($tenantId: String!) {
                    getPublicTokenV1(tenantId: $tenantId) {
                        access_token
                        refresh_token
                    }
                }
            """,
            schema=validate.Schema(
                {
                    "getPublicTokenV1": {
                        "access_token": str,
                        "refresh_token": str,
                    },
                },
                validate.get(("getPublicTokenV1", "access_token")),
            ),
        )

    def _gql_fetch_video_stream_v2(self, token: str, stream_type: str, stream_id: str):
        # noinspection GraphQLUnresolvedReference
        return self._gql(
            token=token,
            headers={
                "x-device-id": '{"platform":"web","type":"web"}',
            },
            operation_name="FetchVideoStreamV2",
            variables={
                "type": stream_type,
                "getVideoStreamByIdV2Id": stream_id,
            },
            # language=graphql
            query="""
                  query FetchVideoStreamV2($type: StreamType!, $getVideoStreamByIdV2Id: String!) {
                      getVideoStreamByIdV2(type: $type, id: $getVideoStreamByIdV2Id) {
                          ... on StreamData {
                              hls {
                                  streamUri
                                  drmServer
                                  certificateUri
                              }
                          }
                      }
                  }
            """,
            schema=validate.Schema(
                {
                    "getVideoStreamByIdV2": {
                        validate.optional("hls"): {
                            "streamUri": validate.url(),
                            "drmServer": str,
                            "certificateUri": str,
                        },
                    },
                },
                validate.get(("getVideoStreamByIdV2", "hls")),
                validate.none_or_all(
                    validate.union_get(
                        "streamUri",
                        "drmServer",
                        "certificateUri",
                    ),
                ),
            ),
        )

    def _get_tenant_id(self):
        return self.session.http.get(
            self.url,
            schema=validate.Schema(
                validate.parse_html(),
                validate.xml_xpath_string(".//script[contains(text(),'tenantId')][1]/text()"),
                validate.none_or_all(
                    validate.nextjs_inline_rsc(),
                    validate.transform(lambda obj: next(search_dict(obj, "tenantId"), None)),
                    validate.any(str, None),
                ),
            ),
        )

    def _get_streams(self):
        if not (tenant_id := self._get_tenant_id()):
            log.error("tenant-id not found")
            return

        if not (token := self._gql_get_public_token_v1(tenant_id=tenant_id)):
            log.error("public-token-v1 not found")
            return

        if self.matches["live"]:
            args = "CHANNEL", self.match["channel"]
        else:
            raise PluginError

        if not (stream_data := self._gql_fetch_video_stream_v2(token, *args)):
            log.error("Missing stream data")
            return

        hls_url, drm, cert = stream_data
        if drm or cert:
            log.error("DRM restricted content")
            return

        return HLSStream.parse_variant_playlist(self.session, hls_url)


__plugin__ = LNK
