import html
import re
import time

from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin


CCTNS_BASE_URL = (
    "http://10.135.55.21/"
    "CCTNSWeb/"
)

CCTNS_HOME_URL = urljoin(
    CCTNS_BASE_URL,
    "Home.aspx"
)

VPN_LIST_URL = urljoin(
    CCTNS_BASE_URL,
    "Citizen/CharacterCertificate/"
    "ReviewRecommendationbySPDocumentUploadLink.aspx"
)


DETAIL_POST_TIMEOUT_MS = 150000
PDF_POST_TIMEOUT_MS = 180000
MAX_DOWNLOAD_ATTEMPTS = 3
RETRY_WAIT_SECONDS = 4


class ASPNetHTMLParser(HTMLParser):
    """
    ASP.NET response HTML से:

    - hidden input fields
    - anchor/link controls
    - form action

    निकालता है।
    """

    def __init__(self):
        super().__init__(
            convert_charrefs=True
        )

        self.hidden_fields = {}
        self.links = []
        self.form_action = ""

        self._active_link = None
        self._link_text_parts = []

    def handle_starttag(
        self,
        tag,
        attrs
    ):
        attrs_dict = {
            str(key).lower(): value
            for key, value in attrs
        }

        tag = tag.lower()

        if tag == "form":
            if not self.form_action:
                self.form_action = (
                    attrs_dict.get(
                        "action",
                        ""
                    )
                    or ""
                )

        elif tag == "input":
            input_type = (
                attrs_dict.get(
                    "type",
                    ""
                )
                or ""
            ).lower()

            input_name = (
                attrs_dict.get(
                    "name",
                    ""
                )
                or ""
            )

            input_value = (
                attrs_dict.get(
                    "value",
                    ""
                )
                or ""
            )

            if (
                input_type == "hidden"
                and input_name
            ):
                self.hidden_fields[
                    input_name
                ] = input_value

        elif tag == "a":
            self._active_link = {
                "id": (
                    attrs_dict.get(
                        "id",
                        ""
                    )
                    or ""
                ),
                "name": (
                    attrs_dict.get(
                        "name",
                        ""
                    )
                    or ""
                ),
                "href": (
                    attrs_dict.get(
                        "href",
                        ""
                    )
                    or ""
                ),
                "onclick": (
                    attrs_dict.get(
                        "onclick",
                        ""
                    )
                    or ""
                ),
                "text": ""
            }

            self._link_text_parts = []

    def handle_data(self, data):
        if self._active_link is not None:
            self._link_text_parts.append(
                data
            )

    def handle_endtag(self, tag):
        if (
            tag.lower() == "a"
            and self._active_link is not None
        ):
            self._active_link["text"] = (
                "".join(
                    self._link_text_parts
                )
                .strip()
            )

            self.links.append(
                self._active_link
            )

            self._active_link = None
            self._link_text_parts = []


class VPNDownloadManager:

    def __init__(
        self,
        database,
        browser_manager,
        config_manager,
        logger=None
    ):
        self.database = database
        self.browser_manager = browser_manager
        self.config_manager = config_manager
        self.config = config_manager
        self.logger = logger

        self.stop_requested = False

        if self.config_manager is None:
            raise Exception(
                "Config Manager not available."
            )

        self.download_dir = Path(
            self.config_manager.download_path
        )

        self.download_dir.mkdir(
            parents=True,
            exist_ok=True
        )

    # =====================================================
    # Logging
    # =====================================================

    def log(self, message):
        if self.logger:
            self.logger.info(
                str(message)
            )

    def warning(self, message):
        if self.logger:
            self.logger.warning(
                str(message)
            )

    # =====================================================
    # Browser / session
    # =====================================================

    def get_cctns_page(self):
        method = getattr(
            self.browser_manager,
            "get_cctns_page",
            None
        )

        if callable(method):
            page = method()

            if page is not None:
                return page

        raise Exception(
            "Logged-in CCTNS browser page नहीं मिला।"
        )

    def ensure_logged_in(self, page):
        method = getattr(
            self.browser_manager,
            "is_cctns_logged_in",
            None
        )

        if callable(method):
            if method(page):
                return True

        current_url = (
            page.url or ""
        ).lower()

        if (
            "/cctnsweb/home.aspx"
            in current_url
            or "/cctnsweb/citizen/"
            in current_url
        ):
            return True

        raise Exception(
            "CCTNS session expired or login not detected."
        )

    # =====================================================
    # Locator helper
    # =====================================================

    def find_visible_locator(
        self,
        page,
        selectors
    ):
        for selector in selectors:
            try:
                locator = page.locator(
                    selector
                ).first

                if (
                    locator.count() > 0
                    and locator.is_visible()
                ):
                    return locator

            except Exception:
                continue

        try:
            for frame in page.frames:
                for selector in selectors:
                    try:
                        locator = frame.locator(
                            selector
                        ).first

                        if (
                            locator.count() > 0
                            and locator.is_visible()
                        ):
                            return locator

                    except Exception:
                        continue

        except Exception:
            pass

        return None

    # =====================================================
    # Pending list navigation
    # =====================================================

    def open_pending_list(self):
        page = self.get_cctns_page()

        self.ensure_logged_in(
            page
        )

        current_url = (
            page.url or ""
        ).lower()

        if (
            "reviewrecommendationbyspdocumentuploadlink.aspx"
            in current_url
        ):
            self.set_records_per_page_50(
                page
            )

            self.log(
                "VPN pending certificate list already open."
            )

            return page

        self.log(
            "Opening Citizen Services menu..."
        )

        citizen_menu = self.find_visible_locator(
            page,
            [
                "text=नागरिक सेवाएं",
                "text=नागरिक सेवायें",
                "text=नागरिक सेवाएँ",
                "a:has-text('नागरिक सेवाएं')",
                "a:has-text('नागरिक सेवायें')",
                "a:has-text('नागरिक सेवाएँ')"
            ]
        )

        if citizen_menu is None:
            raise Exception(
                "नागरिक सेवाएं menu नहीं मिला।"
            )

        try:
            citizen_menu.hover()
        except Exception:
            pass

        page.wait_for_timeout(
            1000
        )

        pending_option = self.find_visible_locator(
            page,
            [
                "text=डिजिटल हस्ताक्षर दस्तावेज अपलोड करें",
                "text=डिजिटल हस्ताक्षर दस्तावेज़ अपलोड करें",
                "a:has-text('डिजिटल हस्ताक्षर दस्तावेज अपलोड करें')",
                "a:has-text('डिजिटल हस्ताक्षर दस्तावेज़ अपलोड करें')",
                "a[href*='ReviewRecommendationbySPDocumentUploadLink']"
            ]
        )

        if pending_option is None:
            try:
                citizen_menu.click()

                page.wait_for_timeout(
                    1000
                )

            except Exception:
                pass

            pending_option = self.find_visible_locator(
                page,
                [
                    "text=डिजिटल हस्ताक्षर दस्तावेज अपलोड करें",
                    "text=डिजिटल हस्ताक्षर दस्तावेज़ अपलोड करें",
                    "a:has-text('डिजिटल हस्ताक्षर दस्तावेज अपलोड करें')",
                    "a:has-text('डिजिटल हस्ताक्षर दस्तावेज़ अपलोड करें')",
                    "a[href*='ReviewRecommendationbySPDocumentUploadLink']"
                ]
            )

        if pending_option is None:
            raise Exception(
                "डिजिटल हस्ताक्षर दस्तावेज अपलोड करें option नहीं मिला।"
            )

        pending_option.click()

        try:
            page.wait_for_url(
                "**/ReviewRecommendationbySPDocumentUploadLink.aspx*",
                timeout=60000
            )

        except Exception:
            page.wait_for_timeout(
                3000
            )

        current_url = (
            page.url or ""
        ).lower()

        if "login.aspx" in current_url:
            raise Exception(
                "CCTNS session logout हो गया। पुनः login करें।"
            )

        if (
            "reviewrecommendationbyspdocumentuploadlink.aspx"
            not in current_url
        ):
            raise Exception(
                "Pending list नहीं खुली। "
                f"Current URL: {page.url}"
            )

        self.set_records_per_page_50(
            page
        )

        self.log(
            "VPN pending certificate list opened successfully."
        )

        return page

    # =====================================================
    # Records per page
    # =====================================================

    def set_records_per_page_50(
        self,
        page
    ):
        selects = page.locator(
            "select"
        )

        for index in range(
            selects.count()
        ):
            select_box = selects.nth(
                index
            )

            try:
                option_texts = (
                    select_box
                    .locator("option")
                    .all_text_contents()
                )

                options = {
                    str(item).strip()
                    for item in option_texts
                }

                if "50" not in options:
                    continue

                try:
                    current_value = (
                        select_box.input_value()
                    )

                    if current_value == "50":
                        self.log(
                            "Records per page already set to 50."
                        )
                        return True

                except Exception:
                    pass

                try:
                    select_box.select_option(
                        label="50"
                    )

                except Exception:
                    select_box.select_option(
                        value="50"
                    )

                page.wait_for_timeout(
                    3000
                )

                self.log(
                    "Records per page set to 50."
                )

                return True

            except Exception:
                continue

        self.warning(
            "Records-per-page selector नहीं मिला। "
            "Current page size use होगी।"
        )

        return False

    # =====================================================
    # ASP.NET field extraction
    # =====================================================

    def get_browser_form_data(
        self,
        page
    ):
        """
        Current pending-list browser page के सभी form controls पढ़ता है।
        Hidden fields के साथ non-submit input/select values भी रखता है।
        """

        form_data = {}

        controls = page.locator(
            "input[name], select[name], textarea[name]"
        )

        for index in range(
            controls.count()
        ):
            control = controls.nth(
                index
            )

            try:
                name = (
                    control.get_attribute(
                        "name"
                    )
                    or ""
                )

                if not name:
                    continue

                tag_name = (
                    control.evaluate(
                        "element => element.tagName"
                    )
                    or ""
                ).lower()

                input_type = (
                    control.get_attribute(
                        "type"
                    )
                    or ""
                ).lower()

                if input_type in {
                    "submit",
                    "button",
                    "image",
                    "file"
                }:
                    continue

                if input_type in {
                    "checkbox",
                    "radio"
                }:
                    try:
                        if not control.is_checked():
                            continue
                    except Exception:
                        continue

                if tag_name == "select":
                    value = (
                        control.input_value()
                    )

                else:
                    value = (
                        control.input_value()
                    )

                form_data[
                    name
                ] = value

            except Exception:
                continue

        return form_data

    def parse_html_document(
        self,
        html_text
    ):
        parser = ASPNetHTMLParser()

        parser.feed(
            html_text
        )

        return parser

    def make_postback_form(
        self,
        base_fields,
        event_target,
        event_argument=""
    ):
        form_data = dict(
            base_fields
        )

        form_data[
            "__EVENTTARGET"
        ] = event_target

        form_data[
            "__EVENTARGUMENT"
        ] = event_argument

        # Grid event के समय पुराने button values नहीं भेजें
        keys_to_remove = []

        for key in form_data:
            lowered = key.lower()

            if (
                "button" in lowered
                or lowered.endswith("$btn")
            ):
                keys_to_remove.append(
                    key
                )

        for key in keys_to_remove:
            form_data.pop(
                key,
                None
            )

        return form_data

    # =====================================================
    # Read certificate + event targets
    # =====================================================

    def read_pending_records(
        self,
        page
    ):
        records = []
        seen = set()

        links = page.locator(
            "a[href*='__doPostBack']"
        )

        for index in range(
            links.count()
        ):
            link = links.nth(
                index
            )

            try:
                text_value = (
                    link.inner_text()
                    .strip()
                )

                if not re.fullmatch(
                    r"\d{10,15}",
                    text_value
                ):
                    continue

                href = (
                    link.get_attribute(
                        "href"
                    )
                    or ""
                )

                event_target = (
                    self.extract_postback_target(
                        href
                    )
                )

                if not event_target:
                    continue

                if text_value in seen:
                    continue

                seen.add(
                    text_value
                )

                records.append({
                    "certificate_no": text_value,
                    "event_target": event_target,
                    "event_argument": ""
                })

            except Exception:
                continue

        return records

    def extract_postback_target(
        self,
        javascript_text
    ):
        javascript_text = html.unescape(
            javascript_text or ""
        )

        match = re.search(
            r"__doPostBack\(\s*['\"]"
            r"([^'\"]+)"
            r"['\"]\s*,\s*['\"]"
            r"([^'\"]*)"
            r"['\"]\s*\)",
            javascript_text
        )

        if not match:
            return None

        return match.group(1)

    # =====================================================
    # Detail page parsing
    # =====================================================

    def find_hindi_download_target(
        self,
        parser
    ):
        """
        Detail HTML में Hindi PDF link और उसका __EVENTTARGET खोजता है।
        """

        hindi_keywords = [
            "हिंदी",
            "हिन्दी",
            "download-hin",
            "download hindi",
            "प्रमाणपत्र डाउनलोड"
        ]

        for link in parser.links:
            text_value = (
                link.get(
                    "text",
                    ""
                )
                or ""
            ).strip()

            href = (
                link.get(
                    "href",
                    ""
                )
                or ""
            )

            onclick = (
                link.get(
                    "onclick",
                    ""
                )
                or ""
            )

            combined_text = (
                f"{text_value} {href} {onclick}"
            ).lower()

            if not any(
                keyword.lower()
                in combined_text
                for keyword in hindi_keywords
            ):
                continue

            event_target = (
                self.extract_postback_target(
                    href
                )
                or self.extract_postback_target(
                    onclick
                )
            )

            if event_target:
                return event_target

        # ID/name आधारित fallback
        for link in parser.links:
            combined_identity = (
                f"{link.get('id', '')} "
                f"{link.get('name', '')} "
                f"{link.get('href', '')}"
            ).lower()

            if (
                "download"
                in combined_identity
                and (
                    "pdf" in combined_identity
                    or "hindi" in combined_identity
                    or "hin" in combined_identity
                )
            ):
                event_target = (
                    self.extract_postback_target(
                        link.get(
                            "href",
                            ""
                        )
                    )
                    or self.extract_postback_target(
                        link.get(
                            "onclick",
                            ""
                        )
                    )
                )

                if event_target:
                    return event_target

        return None

    # =====================================================
    # HTTP response validation
    # =====================================================

    def response_is_login_page(
        self,
        response,
        body_bytes
    ):
        response_url = (
            response.url or ""
        ).lower()

        if "login.aspx" in response_url:
            return True

        text_content = body_bytes.decode(
            "utf-8",
            errors="ignore"
        ).lower()

        login_markers = [
            "officer login",
            "forgot password",
            "username",
            "password"
        ]

        marker_count = sum(
            marker in text_content
            for marker in login_markers
        )

        return marker_count >= 3

    def response_is_pdf(
        self,
        response,
        body_bytes
    ):
        headers = response.headers

        content_type = (
            headers.get(
                "content-type",
                ""
            )
            or ""
        ).lower()

        content_disposition = (
            headers.get(
                "content-disposition",
                ""
            )
            or ""
        ).lower()

        return (
            body_bytes[:5] == b"%PDF-"
            or "application/pdf"
            in content_type
            or ".pdf"
            in content_disposition
        )

    # =====================================================
    # Direct POST single download
    # =====================================================

    def download_record_via_post(
        self,
        page,
        list_form_data,
        record
    ):
        certificate_no = record[
            "certificate_no"
        ]

        output_file = (
            self.download_dir
            / f"{certificate_no}.pdf"
        )

        # ---------------------------------------------
        # POST 1: Pending list → Detail page
        # ---------------------------------------------

        detail_form = self.make_postback_form(
            base_fields=list_form_data,
            event_target=record[
                "event_target"
            ],
            event_argument=record.get(
                "event_argument",
                ""
            )
        )

        detail_response = (
            page.context.request.post(
                VPN_LIST_URL,
                form=detail_form,
                headers={
                    "Referer": VPN_LIST_URL,
                    "Origin": (
                        "http://10.135.55.21"
                    )
                },
                timeout=DETAIL_POST_TIMEOUT_MS
            )
        )

        if not detail_response.ok:
            raise Exception(
                "Detail POST failed. "
                f"HTTP {detail_response.status}"
            )

        detail_bytes = (
            detail_response.body()
        )

        if self.response_is_login_page(
            detail_response,
            detail_bytes
        ):
            raise Exception(
                "CCTNS session expired during detail POST."
            )

        # कुछ portals detail request पर ही PDF दे सकते हैं
        if self.response_is_pdf(
            detail_response,
            detail_bytes
        ):
            self.save_pdf(
                output_file,
                detail_bytes
            )

            return output_file

        detail_html = (
            detail_bytes.decode(
                "utf-8",
                errors="ignore"
            )
        )

        detail_parser = (
            self.parse_html_document(
                detail_html
            )
        )

        download_event_target = (
            self.find_hindi_download_target(
                detail_parser
            )
        )

        if not download_event_target:
            useful_controls = []

            for link in detail_parser.links:
                text_value = (
                    link.get(
                        "text",
                        ""
                    )
                    or ""
                ).strip()

                href = (
                    link.get(
                        "href",
                        ""
                    )
                    or ""
                )

                if (
                    "download"
                    in (
                        f"{text_value} {href}"
                    ).lower()
                    or "डाउनलोड"
                    in text_value
                ):
                    useful_controls.append(
                        f"TEXT={text_value!r}, "
                        f"HREF={href!r}"
                    )

            debug_text = (
                " | ".join(
                    useful_controls[:10]
                )
                or "No download controls found"
            )

            raise Exception(
                "Detail page में Hindi PDF POST target नहीं मिला। "
                f"Controls: {debug_text}"
            )

        detail_post_url = urljoin(
            detail_response.url,
            detail_parser.form_action
            or detail_response.url
        )

        download_form = (
            self.make_postback_form(
                base_fields=(
                    detail_parser
                    .hidden_fields
                ),
                event_target=(
                    download_event_target
                )
            )
        )

        # ---------------------------------------------
        # POST 2: Detail page → Hindi PDF
        # ---------------------------------------------

        pdf_response = (
            page.context.request.post(
                detail_post_url,
                form=download_form,
                headers={
                    "Referer": (
                        detail_response.url
                    ),
                    "Origin": (
                        "http://10.135.55.21"
                    )
                },
                timeout=PDF_POST_TIMEOUT_MS
            )
        )

        if not pdf_response.ok:
            raise Exception(
                "PDF POST failed. "
                f"HTTP {pdf_response.status}"
            )

        pdf_bytes = (
            pdf_response.body()
        )

        if self.response_is_login_page(
            pdf_response,
            pdf_bytes
        ):
            raise Exception(
                "CCTNS session expired during PDF POST."
            )

        if not self.response_is_pdf(
            pdf_response,
            pdf_bytes
        ):
            response_text = (
                pdf_bytes.decode(
                    "utf-8",
                    errors="ignore"
                )
            )

            raise Exception(
                "CCTNS PDF response नहीं मिला। "
                f"Response URL: {pdf_response.url}, "
                f"Size: {len(pdf_bytes)}, "
                f"Preview: {response_text[:150]!r}"
            )

        self.save_pdf(
            output_file,
            pdf_bytes
        )

        return output_file

    def save_pdf(
        self,
        output_file,
        pdf_bytes
    ):
        if len(pdf_bytes) < 5000:
            raise Exception(
                "Downloaded PDF बहुत छोटी या corrupt है। "
                f"Size: {len(pdf_bytes)} bytes"
            )

        with open(
            output_file,
            "wb"
        ) as pdf_file:
            pdf_file.write(
                pdf_bytes
            )

        if (
            not output_file.exists()
            or output_file.stat().st_size
            < 5000
        ):
            try:
                output_file.unlink()
            except Exception:
                pass

            raise Exception(
                "PDF file सही तरीके से save नहीं हुई।"
            )
        # =====================================================
    # Retry / Resume VPN Batch
    # =====================================================

    def get_latest_retryable_vpn_batch(self):
        """
        ऐसा latest VPN batch खोजता है जिसमें Pending या Failed jobs हों।
        """

        cursor = self.database.execute(
            """
            SELECT
                b.id,
                b.batch_name
            FROM batches b
            WHERE b.batch_name LIKE 'VPN_PENDING_%'
              AND EXISTS (
                    SELECT 1
                    FROM jobs j
                    WHERE j.batch_id = b.id
                      AND j.download_status IN ('Pending', 'Failed')
              )
            ORDER BY b.id DESC
            LIMIT 1
            """
        )

        row = cursor.fetchone()

        if not row:
            return None

        try:
            return dict(row)
        except Exception:
            return {
                "id": row[0],
                "batch_name": row[1]
            }

    def reset_failed_jobs(
        self,
        batch_id
    ):
        """
        चुने गए VPN batch की Failed jobs को Pending करता है।
        """

        cursor = self.database.execute(
            """
            SELECT COUNT(*)
            FROM jobs
            WHERE batch_id = ?
              AND download_status = 'Failed'
            """,
            (batch_id,)
        )

        row = cursor.fetchone()

        failed_count = (
            int(row[0])
            if row
            else 0
        )

        if failed_count > 0:
            self.database.execute(
                """
                UPDATE jobs
                SET
                    download_status = 'Pending',
                    remarks = NULL
                WHERE batch_id = ?
                  AND download_status = 'Failed'
                """,
                (batch_id,)
            )

        return failed_count

    def remove_stale_vpn_jobs(
        self,
        batch_id,
        current_records,
        message_callback=None
    ):
        """
        Existing VPN batch से वे Pending/Failed jobs हटाता है
        जो अब CCTNS portal की current pending list में मौजूद नहीं हैं।

        Completed jobs सुरक्षित रहेंगी।
        """

        portal_certificate_numbers = {
            str(record["certificate_no"]).strip()
            for record in current_records
            if record.get("certificate_no")
        }

        if not portal_certificate_numbers:
            raise Exception(
                "Portal pending list खाली मिली। "
                "Safety के कारण database cleanup नहीं किया गया।"
            )

        rows = self.database.execute(
            """
            SELECT
                id,
                certificate_no,
                download_status
            FROM jobs
            WHERE batch_id = ?
            AND download_status IN ('Pending', 'Failed')
            """,
            (batch_id,)
        ).fetchall()

        stale_job_ids = []
        stale_certificate_numbers = []

        for row in rows:
            try:
                job = dict(row)
            except Exception:
                job = {
                    "id": row[0],
                    "certificate_no": row[1],
                    "download_status": row[2]
                }

            certificate_no = str(
                job["certificate_no"]
            ).strip()

            if certificate_no not in portal_certificate_numbers:
                stale_job_ids.append(
                    job["id"]
                )

                stale_certificate_numbers.append(
                    certificate_no
                )

        for job_id in stale_job_ids:
            self.database.execute(
                """
                DELETE FROM jobs
                WHERE id = ?
                AND batch_id = ?
                AND download_status IN ('Pending', 'Failed')
                """,
                (
                    job_id,
                    batch_id
                )
            )

        try:
            self.database.execute(
                """
                UPDATE batches
                SET total_records = (
                    SELECT COUNT(*)
                    FROM jobs
                    WHERE batch_id = ?
                )
                WHERE id = ?
                """,
                (
                    batch_id,
                    batch_id
                )
            )
        
        except Exception:
            pass

        if message_callback:
            message_callback(
                "VPN pending jobs synced with portal. "
                f"Portal Pending: {len(portal_certificate_numbers)}, "
                f"Old Pending/Failed Removed: {len(stale_job_ids)}"
            )

            if stale_certificate_numbers:
                message_callback(
                    "Removed stale certificates: "
                    + ", ".join(
                        stale_certificate_numbers
                    )
                )

        return {
            "portal_pending": len(
                portal_certificate_numbers
            ),
            "removed": len(
                stale_job_ids
            ),
            "removed_certificates": (
                stale_certificate_numbers
            )
        }
    def sync_current_records_to_batch(
        self,
        batch_id,
        records
    ):
        """
        Current VPN pending list के नए records को existing batch में जोड़ता है।
        Existing records skip हो जाते हैं।
        """

        result = self.database.add_jobs(
            batch_id=batch_id,
            certificate_list=records
        )

        try:
            self.database.execute(
                """
                UPDATE batches
                SET total_records = (
                    SELECT COUNT(*)
                    FROM jobs
                    WHERE batch_id = ?
                )
                WHERE id = ?
                """,
                (
                    batch_id,
                    batch_id
                )
            )
        except Exception:
            # अगर batches schema में total_records update supported न हो
            pass

        return result

    def prepare_vpn_batch(
        self,
        records,
        message_callback=None
    ):
        """
        Retry योग्य पुराना VPN batch हो तो उसे resume करता है।
        अन्यथा नया batch बनाता है।
        """

        existing_batch = (
            self.get_latest_retryable_vpn_batch()
        )

        if existing_batch:
            batch_id = existing_batch["id"]

    # Portal पर अब मौजूद नहीं पुराने Pending/Failed jobs हटाएँ
            cleanup_result = self.remove_stale_vpn_jobs(
                batch_id=batch_id,
                current_records=records,
                message_callback=message_callback
            )

    # केवल portal पर मौजूद failed jobs ही दोबारा Pending होंगी
            reset_count = self.reset_failed_jobs(
                batch_id
            )

    # Portal की current pending list के नए records add करें
            sync_result = (
                self.sync_current_records_to_batch(
                    batch_id,
                    records
                )
            )
            if message_callback:
                message_callback(
                    f"Existing VPN batch resumed: {batch_id}"
                )

                message_callback(
                    f"Failed jobs reset to Pending: {reset_count}"
                )

                message_callback(
                    "Current pending records synced. "
                    f"Inserted: {sync_result.get('inserted', 0)}, "
                    f"Skipped: {sync_result.get('skipped', 0)}"
                )

                return {
                    "batch_id": batch_id,
                    "batch_name": existing_batch.get(
                    "batch_name",
                    ""
                ),
                "resumed": True,
                "reset_failed": reset_count,
                "removed_stale": cleanup_result.get(
                "removed",
                0
                ),
                "inserted": sync_result.get(
                "inserted",
                0
                ),
                "skipped": sync_result.get(
                    "skipped",
                    0
                )
            }

        batch_result = self.create_vpn_batch(
            records
        )

        batch_result["resumed"] = False
        batch_result["reset_failed"] = 0

        if message_callback:
            message_callback(
                "New VPN batch created: "
                f"{batch_result['batch_id']}"
            )

        return batch_result

    def get_pending_jobs_for_batch(
        self,
        batch_id
    ):
        """
        Batch की केवल Pending jobs लौटाता है।
        """

        cursor = self.database.execute(
            """
            SELECT
                id,
                certificate_no,
                download_status
            FROM jobs
            WHERE batch_id = ?
              AND download_status = 'Pending'
            ORDER BY id ASC
            """,
            (batch_id,)
        )

        rows = cursor.fetchall()

        jobs = []

        for row in rows:
            try:
                jobs.append(
                    dict(row)
                )
            except Exception:
                jobs.append({
                    "id": row[0],
                    "certificate_no": row[1],
                    "download_status": row[2]
                })

        return jobs
    # =====================================================
    # Batch
    # =====================================================

    def create_vpn_batch(
        self,
        records
    ):
        batch_name = (
            datetime.now().strftime(
                "VPN_PENDING_%Y%m%d_%H%M%S"
            )
        )

        batch_id = (
            self.database.create_batch(
                batch_name=batch_name,
                total_records=len(records)
            )
        )

        result = (
            self.database.add_jobs(
                batch_id=batch_id,
                certificate_list=records
            )
        )

        return {
            "batch_id": batch_id,
            "batch_name": batch_name,
            "inserted": result.get(
                "inserted",
                0
            ),
            "skipped": result.get(
                "skipped",
                0
            )
        }

    # =====================================================
    # Fresh pending-list state
    # =====================================================

    def refresh_pending_list_state(
        self,
        message_callback=None
    ):
        """
        हर certificate attempt से पहले pending-list page को fresh करता है।

        इससे नया ASP.NET __VIEWSTATE / __EVENTVALIDATION मिलता है और
        stale postback state reuse नहीं होती।
        """

        page = self.get_cctns_page()

        current_url = (
            page.url or ""
        ).lower()

        if (
            "reviewrecommendationbyspdocumentuploadlink.aspx"
            not in current_url
        ):
            page = self.open_pending_list()

        else:
            try:
                page.reload(
                    wait_until="domcontentloaded",
                    timeout=60000
                )

            except Exception as error:
                current_url = (
                    page.url or ""
                ).lower()

                if (
                    "reviewrecommendationbyspdocumentuploadlink.aspx"
                    not in current_url
                ):
                    raise Exception(
                        "Pending list refresh failed: "
                        f"{error}"
                    )

            page.wait_for_timeout(
                1500
            )

        self.ensure_logged_in(
            page
        )

        current_url = (
            page.url or ""
        ).lower()

        if (
            "reviewrecommendationbyspdocumentuploadlink.aspx"
            not in current_url
        ):
            page = self.open_pending_list()

        try:
            self.set_records_per_page_50(
                page
            )
        except Exception:
            pass

        records = self.read_pending_records(
            page
        )

        if not records:
            raise Exception(
                "Fresh pending list से certificate targets नहीं मिले।"
            )

        form_data = self.get_browser_form_data(
            page
        )

        if not form_data.get(
            "__VIEWSTATE"
        ):
            raise Exception(
                "Fresh pending list का __VIEWSTATE नहीं मिला।"
            )

        record_map = {
            str(record["certificate_no"]).strip(): record
            for record in records
        }

        if message_callback:
            message_callback(
                "Fresh CCTNS pending-list state loaded."
            )

        return (
            page,
            record_map,
            form_data
        )

    def download_certificate_via_browser(
        self,
        page,
        certificate_no
    ):
        """
        Pending list से certificate खोलकर browser के वास्तविक
        Hindi download control से PDF download करता है।

        APIRequestContext POST का उपयोग नहीं करता।
        """

        certificate_no = str(
            certificate_no
        ).strip()

        current_url = (
            page.url or ""
        ).lower()

        if (
            "reviewrecommendationbyspdocumentuploadlink.aspx"
            not in current_url
        ):
            page = self.open_pending_list()

    # GridView के certificate links
        links = page.locator(
            "a[id*='lnkServiceRequestNo']"
        )

        certificate_link = None
        visible_numbers = []

        for index in range(
            links.count()
        ):
            link = links.nth(
                index
            )

            try:
                text_value = (
                    link.inner_text(
                        timeout=3000
                    )
                    .replace("\xa0", "")
                    .strip()
                )

                text_value = re.sub(
                    r"\s+",
                    "",
                    text_value
                )   

                if text_value:
                    visible_numbers.append(
                        text_value
                    )

                if text_value == certificate_no:
                    certificate_link = link
                    break

            except Exception:
                continue

        if certificate_link is None:
            raise Exception(
                f"Certificate {certificate_no} pending list में नहीं मिला। "
                f"Visible: {visible_numbers}"
            )

        try:
            certificate_link.scroll_into_view_if_needed(
                timeout=5000
            )
        except Exception:
            pass

    # Certificate detail page खोलें
        certificate_link.click(
            timeout=30000
        )

        try:
            page.wait_for_url(
                "**/UploadSignedDocument.aspx*",
                timeout=45000
            )
        except Exception:
            page.wait_for_timeout(
                3000
            )

        current_url = (
            page.url or ""
        ).lower()

        if "login.aspx" in current_url:
            raise Exception(
                "CCTNS session expired."
            )

        if "uploadsigneddocument.aspx" not in current_url:
            raise Exception(
                "Certificate detail page नहीं खुला। "
                f"Current URL: {page.url}"
            )

    # Hindi certificate download link
        hindi_link = page.locator(
            "#ContentPlaceHolder1_lnkDownloadPDF"
        ).first

        if hindi_link.count() == 0:
            hindi_link = page.get_by_text(
                "प्रमाणपत्र डाउनलोड करें(हिंदी)",
                exact=True
            ).first

        if hindi_link.count() == 0:
            raise Exception(
                "Hindi certificate download link नहीं मिला।"
            )

        output_file = (
            self.download_dir
            / f"{certificate_no}.pdf"
        )

    # वास्तविक browser download
        with page.expect_download(
            timeout=120000
        ) as download_info:
            try:
                hindi_link.click(
                    timeout=30000
                )
            except Exception:
                hindi_link.evaluate(
                    "element => element.click()"
                )

        download = download_info.value

        download.save_as(
            str(output_file)
        )

        if not output_file.exists():
            raise Exception(
                "Downloaded PDF save नहीं हुई।"
            )

        if output_file.stat().st_size < 5000:
            output_file.unlink(
                missing_ok=True
            )

            raise Exception(
                "Downloaded PDF corrupt या बहुत छोटी है।"
            )

        return output_file

    # =====================================================
    # Retry-safe single certificate download
    # =====================================================

    def download_certificate_with_retry(
        self,
        certificate_no,
        message_callback=None
    ):
        """
        Browser-based download with retry.

        Timeout/ECONNRESET के बाद fresh pending list खोलकर retry करता है।
        """

        last_error = None
        max_attempts = 3

        for attempt in range(
            1,
            max_attempts + 1
        ):
            if self.stop_requested:
                raise Exception(
                    "VPN download stopped by user."
                )

            try:
                if message_callback:
                    message_callback(
                        f"{certificate_no}: Attempt "
                        f"{attempt}/{max_attempts}"
                    )

            # हर attempt में exact pending list fresh खोलें
                page = self.get_cctns_page()

                current_url = (
                    page.url or ""
                ).lower()

                if "login.aspx" in current_url:
                    raise Exception(
                        "CCTNS session expired."
                    )

                if (
                    "reviewrecommendationbyspdocumentuploadlink.aspx"
                    not in current_url
                ):
                    page.evaluate(
                        """
                        url => {
                            window.location.href = url;
                        }
                        """,
                        VPN_LIST_URL
                    )

                    try:
                        page.wait_for_url(
                            "**/ReviewRecommendationbySPDocumentUploadLink.aspx*",
                            timeout=60000
                        )
                    except Exception:
                        page.wait_for_timeout(
                            3000
                        )

                else:
                    try:
                        page.reload(
                            wait_until="domcontentloaded",
                            timeout=60000
                        )
                    except Exception:
                        pass

                page.wait_for_timeout(
                    1500
                )

                try:
                    self.set_records_per_page_50(
                        page
                    )
                except Exception:
                    pass

                page.wait_for_timeout(
                    1200
                )

                return self.download_certificate_via_browser(
                    page=page,
                    certificate_no=certificate_no
                )

            except Exception as error:
                last_error = error
                error_message = str(
                    error
                )

                self.warning(
                    f"{certificate_no}: Attempt "
                    f"{attempt}/{max_attempts} failed: "
                    f"{error_message}"
                )

                lowered = (
                    error_message.lower()
                )

            if (
                "session expired"
                in lowered
                or "login.aspx"
                in lowered
            ):
                raise Exception(
                    error_message
                )

            if attempt < max_attempts:
                wait_seconds = (
                    attempt * 4
                )

                if message_callback:
                    message_callback(
                        f"{certificate_no}: Retrying after "
                        f"{wait_seconds} seconds..."
                    )

                time.sleep(
                    wait_seconds
                )

        raise Exception(
            f"Download failed after "
            f"{max_attempts} attempts: {last_error}"
        )
    # =====================================================
    # Main workflow
    # =====================================================

    def download_pending_list(
        self,
        progress_callback=None,
        message_callback=None,
        error_callback=None
    ):
        self.stop_requested = False

        # Initial list is only used to prepare/sync the batch.
        page = self.open_pending_list()

        current_records = self.read_pending_records(
            page
        )

        if not current_records:
            raise Exception(
                "Pending list से certificate POST targets नहीं मिले।"
            )

        if message_callback:
            message_callback(
                "Current VPN pending records found: "
                f"{len(current_records)}"
            )

        batch_result = self.prepare_vpn_batch(
            records=current_records,
            message_callback=message_callback
        )

        batch_id = batch_result[
            "batch_id"
        ]

        pending_jobs = self.get_pending_jobs_for_batch(
            batch_id
        )

        if not pending_jobs:
            return {
                "batch_id": batch_id,
                "total": 0,
                "downloaded": 0,
                "failed": 0,
                "skipped": 0,
                "not_visible": 0
            }

        total = len(
            pending_jobs
        )

        downloaded = 0
        failed = 0
        skipped = 0
        not_visible = 0

        if message_callback:
            message_callback(
                f"Jobs ready for VPN download: {total}"
            )

        for index, job in enumerate(
            pending_jobs,
            start=1
        ):
            if self.stop_requested:
                if message_callback:
                    message_callback(
                        "VPN download stopped by user."
                    )
                break

            job_id = job[
                "id"
            ]

            certificate_no = str(
                job["certificate_no"]
            ).strip()

            output_file = (
                self.download_dir
                / f"{certificate_no}.pdf"
            )

            if (
                output_file.exists()
                and output_file.stat().st_size
                >= 5000
            ):
                self.database.mark_downloaded(
                    job_id=job_id,
                    pdf_name=output_file.name,
                    pdf_path=str(output_file)
                )

                skipped += 1

                if message_callback:
                    message_callback(
                        f"{certificate_no}: "
                        "Already downloaded, marked Completed"
                    )

            else:
                try:
                    if message_callback:
                        message_callback(
                            f"VPN Downloading: {certificate_no}"
                        )

                    pdf_path = self.download_certificate_with_retry(
                        certificate_no=certificate_no,
                        message_callback=message_callback
                    )

                    self.database.mark_downloaded(
                        job_id=job_id,
                        pdf_name=pdf_path.name,
                        pdf_path=str(pdf_path)
                    )

                    downloaded += 1

                    if message_callback:
                        message_callback(
                            f"{certificate_no}: "
                            "Downloaded successfully"
                        )

                except Exception as error:
                    error_message = str(
                        error
                    )

                    if (
                        "current pending list में नहीं मिला"
                        in error_message.lower()
                    ):
                        not_visible += 1

                        if message_callback:
                            message_callback(
                                f"{certificate_no}: Current pending list "
                                "में नहीं मिला; Pending रखा गया है।"
                            )

                    else:
                        failed += 1

                        self.database.mark_failed(
                            job_id=job_id,
                            field_name="download_status",
                            remarks=error_message
                        )

                        if error_callback:
                            error_callback(
                                f"{certificate_no}: "
                                f"{error_message}"
                            )

                    lowered = error_message.lower()

                    if (
                        "session expired"
                        in lowered
                        or "login not detected"
                        in lowered
                        or "login.aspx"
                        in lowered
                    ):
                        raise Exception(
                            error_message
                        )

            if progress_callback:
                progress_callback(
                    int(
                        (index / total)
                        * 100
                    )
                )

            # Internal portal पर बहुत तेज लगातार POST न जाएँ।
            time.sleep(
                2.0
            )

        if message_callback:
            message_callback(
                "VPN run summary — "
                f"Downloaded: {downloaded}, "
                f"Failed: {failed}, "
                f"Skipped: {skipped}, "
                f"Not visible: {not_visible}"
            )

        return {
            "batch_id": batch_id,
            "total": total,
            "downloaded": downloaded,
            "failed": failed,
            "skipped": skipped,
            "not_visible": not_visible,
            "resumed": batch_result.get(
                "resumed",
                False
            ),
            "reset_failed": batch_result.get(
                "reset_failed",
                0
            )
        }

    # =====================================================
    # Stop
    # =====================================================

    def stop(self):
        self.stop_requested = True