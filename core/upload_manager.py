import re
import time
from pathlib import Path

from core.vpn_download_manager import VPNDownloadManager


PENDING_LIST_URL_PART = (
    "reviewrecommendationbyspdocumentuploadlink.aspx"
)
PENDING_LIST_URL = (
    "http://10.135.55.21/"
    "CCTNSWeb/Citizen/CharacterCertificate/"
    "ReviewRecommendationbySPDocumentUploadLink.aspx"
)

DETAIL_PAGE_URL_PART = (
    "uploadsigneddocument.aspx"
)


class UploadManager:
    """
    CVAS CCTNS Signed PDF Upload Dry-Test Manager.

    SAFETY MODE:
    - Pending list से certificate select करता है।
    - Detail page certificate verify करता है।
    - Signed PDF filename verify करता है।
    - Upload options select करता है।
    - Choose File में signed PDF लगाता है।
    - Upload button click नहीं करता।
    """

    def __init__(
        self,
        database,
        browser_manager,
        config_manager,
        logger=None
    ):
        self.database = database
        self.browser_manager = browser_manager
        self.config = config_manager
        self.logger = logger

        self.stop_requested = False

        if self.config is None:
            raise Exception(
                "Config Manager not available."
            )

        self.download_dir = Path(
            self.config.download_path
        )

        self.signed_dir = (
            self.download_dir
            / "SIGNED_PDF"
        )

        # Tested VPN navigation module reuse
        self.vpn_navigator = VPNDownloadManager(
            database=self.database,
            browser_manager=self.browser_manager,
            config_manager=self.config,
            logger=self.logger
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
    # Browser / CCTNS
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

    def is_cctns_logged_in(
        self,
        page
    ):
        method = getattr(
            self.browser_manager,
            "is_cctns_logged_in",
            None
        )

        if callable(method):
            try:
                return bool(
                    method(page)
                )
            except Exception:
                pass

        try:
            current_url = (
                page.url or ""
            ).lower()
        except Exception:
            return False

        return (
            "/cctnsweb/home.aspx"
            in current_url
            or "/cctnsweb/citizen/"
            in current_url
        )

    # =====================================================
    # Signed PDF files
    # =====================================================

    def get_signed_files(self):
        if not self.signed_dir.exists():
            raise Exception(
                "Signed PDF folder नहीं मिला: "
                f"{self.signed_dir}"
            )

        signed_files = []

        for pdf_file in sorted(
            self.signed_dir.glob("*.pdf")
        ):
            match = re.fullmatch(
                r"(\d{10,15})_sign\.pdf",
                pdf_file.name,
                flags=re.IGNORECASE
            )

            if not match:
                continue

            file_size = (
                pdf_file.stat().st_size
            )

            if file_size < 5000:
                self.warning(
                    "Small/corrupt signed PDF skipped: "
                    f"{pdf_file.name}"
                )
                continue

            signed_files.append({
                "certificate_no": match.group(1),
                "name": pdf_file.name,
                "path": pdf_file.resolve(),
                "size": file_size
            })

        return signed_files

    # =====================================================
    # Exact pending-list navigation
    # =====================================================

    def reopen_pending_list(
        self,
        message_callback=None
    ):
        """
        Upload popup/detail page से exact pending-list page खोलता है।

        Hidden menu link पर normal Playwright click की जगह
        JavaScript click इस्तेमाल करता है।
        """

        page = self.get_cctns_page()

        if message_callback:
            message_callback(
                "Opening exact CCTNS pending certificate list..."
            )

        current_url = (
            page.url or ""
        ).lower()

    # List पहले से खुली है
        if PENDING_LIST_URL_PART in current_url:
            try:
                self.vpn_navigator.set_records_per_page_50(
                    page
                )
            except Exception:
                pass

            if message_callback:
                message_callback(
                    "Pending certificate list already open."
                )

            return page

    # Popup पहले बंद करें
        popup_closed = self.close_upload_popup(
            page,
            message_callback=message_callback
        )

        page.wait_for_timeout(
        1000
        )

    # Popup बंद न हो तो आगे navigation सुरक्षित नहीं
        if not popup_closed:
            upload_context = self.get_upload_context(
                page
            )

            if upload_context is not None:
                raise Exception(
                    "Upload popup बंद नहीं हुआ। "
                    "Pending list navigation रोकी गई।"
                )

    # Exact href वाला link HTML में hidden menu के अंदर मौजूद है
        exact_selector = (
            "a[href*='ReviewRecommendationbySPDocumentUploadLink.aspx']"
        )

        exact_link = page.locator(
            exact_selector
        ).first

        if exact_link.count() == 0:
        # Frames में देखें
            try:
                for frame in page.frames:
                    candidate = frame.locator(
                        exact_selector
                    ).first

                    if candidate.count() > 0:
                        exact_link = candidate
                        break
            except Exception:
                pass

        if exact_link.count() == 0:
            raise Exception(
                "Exact pending-list link page HTML में नहीं मिला। "
                f"Current URL: {page.url}"
            )

        try:
            href = (
                exact_link.get_attribute(
                    "href"
                )
                or ""
            )

            if message_callback:
                message_callback(
                    f"Pending-list link found: {href}"
                )

        # Hidden submenu होने के कारण normal click नहीं करेंगे
            exact_link.evaluate(
                "element => element.click()"
            )

            try:
                page.wait_for_url(
                    "**/ReviewRecommendationbySPDocumentUploadLink.aspx*",
                timeout=45000
                )

            except Exception:
                page.wait_for_timeout(
                    3000
                )

        except Exception as error:
            raise Exception(
                "Exact pending-list JavaScript click failed: "
                f"{error}"
            )

        current_url = (
            page.url or ""
        ).lower()

        if "login.aspx" in current_url:
            raise Exception(
                "Pending list खोलते समय CCTNS session expire हो गया।"
            )

        if PENDING_LIST_URL_PART not in current_url:
            raise Exception(
                "Pending list नहीं खुली। "
                f"Current URL: {page.url}"
            )

        try:
            self.vpn_navigator.set_records_per_page_50(
                page
            )
        except Exception:
            pass

        if message_callback:
            message_callback(
                "Pending certificate list restored successfully."
            )

        return page
    # =====================================================
    # Locator helpers
    # =====================================================
    def restore_pending_list_after_dry_test(
        self,
        page,
        message_callback=None
    ):
        """
        Dry Test verification के बाद upload popup बंद करने की कोशिश नहीं करता।

        Upload button click किए बिना उसी tab में exact pending-list URL खोलता है।
        इससे selected file discard हो जाती है और अगला certificate process हो सकता है।
        """

        if message_callback:
            message_callback(
                "Dry Test complete. Returning to pending certificate list..."
            )

        try:
        # Hidden popup/menu controls पर निर्भर नहीं रहेंगे
            page.evaluate(
                """
                url => {
                    window.location.href = url;
                }
                """,
                PENDING_LIST_URL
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

        except Exception as error:
            raise Exception(
                "Pending list navigation failed: "
                f"{error}"
            )

        current_url = (
            page.url or ""
        ).lower()

        if "login.aspx" in current_url:
            raise Exception(
                "Pending list खोलते समय CCTNS session expire हो गया।"
            )

        if (
            PENDING_LIST_URL_PART
            not in current_url
        ):
            raise Exception(
                "Pending certificate list नहीं खुली। "
                f"Current URL: {page.url}"
            )

        try:
            self.vpn_navigator.set_records_per_page_50(
                page
            )
        except Exception:
            pass

        if message_callback:
            message_callback(
                "Pending certificate list restored successfully."
            )

        return page
    def find_visible_locator(
        self,
        page,
        selectors
    ):
        """
        Main page और सभी frames में visible locator खोजता है।
        """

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

    def get_upload_context(
        self,
        page
    ):
        """
        जिस page/frame में visible file input है,
        वही context लौटाता है।
        """

        try:
            file_inputs = page.locator(
                "input[type='file']"
            )

            for index in range(
                file_inputs.count()
            ):
                file_input = file_inputs.nth(
                    index
                )

                try:
                    if file_input.is_visible():
                        return page
                except Exception:
                    continue

        except Exception:
            pass

        try:
            for frame in page.frames:
                file_inputs = frame.locator(
                    "input[type='file']"
                )

                for index in range(
                    file_inputs.count()
                ):
                    file_input = (
                        file_inputs.nth(index)
                    )

                    try:
                        if file_input.is_visible():
                            return frame
                    except Exception:
                        continue

        except Exception:
            pass

        return None

    def get_visible_selects_from_context(
        self,
        context
    ):
        visible_selects = []

        try:
            selects = context.locator(
                "select"
            )

            for index in range(
                selects.count()
            ):
                select_box = selects.nth(
                    index
                )

                try:
                    if select_box.is_visible():
                        visible_selects.append(
                            select_box
                        )
                except Exception:
                    continue

        except Exception:
            pass

        return visible_selects

    # =====================================================
    # Open certificate detail page
    # =====================================================
    def open_certificate_record(
        self,
        page,
        certificate_no
    ):
        """
        Pending list में certificate number को GridView links से exact match करता है।

        Hidden spaces / NBSP / DOM refresh को handle करता है।
        Link मिलने के बाद normal click, JavaScript click और force click से
        अधिकतम 3 attempts करता है।
        """

        certificate_no = str(
            certificate_no
        ).strip()

        current_url = (
            page.url or ""
        ).lower()

        if (
            PENDING_LIST_URL_PART
            not in current_url
        ):
            raise Exception(
                "Pending certificate list open नहीं है। "
                f"Current URL: {page.url}"
            )

        def normalize_number(value):
            return re.sub(
                r"\s+",
                "",
                str(value or "").replace(
                    "\xa0",
                    ""
                    )
             )
        
        def find_certificate_link():
            """
            Current GridView DOM से fresh locator खोजता है।
            """

            # सबसे reliable selector: GridView service-request LinkButton
            service_links = page.locator(
                "a[id*='lnkServiceRequestNo']"
            )

            visible_numbers = []

            for link_index in range(
                service_links.count()
            ):
                link = service_links.nth(
                    link_index
                )

                try:
                    link_text = normalize_number(
                        link.inner_text(
                            timeout=3000
                        )
                    )
                
                except Exception:
                    continue

                if link_text:
                    visible_numbers.append(
                        link_text
                    )

                if (
                    link_text
                    == certificate_no
                ):
                    return (
                        link,
                        visible_numbers
                    )

        # Fallback: सभी postback links में certificate खोजें
            postback_links = page.locator(
                "a[href*='__doPostBack']"
            )

            for link_index in range(
                postback_links.count()
            ):
                link = postback_links.nth(
                    link_index
                ) 

                try:
                    link_text = normalize_number(
                        link.inner_text(
                            timeout=3000
                        )
                    )
                except Exception:
                    continue

                if (
                    link_text
                    and link_text not in visible_numbers
                ):
                    visible_numbers.append(
                        link_text
                    )

                if (
                    link_text
                    == certificate_no
                ):
                    return (
                        link,
                        visible_numbers
                    )

        # Final fallback: text-containing anchor
            text_links = page.locator(
                "a",
                has_text=certificate_no
            )

            for link_index in range(
                text_links.count()
            ):
                link = text_links.nth(
                    link_index
                )

                try:
                    link_text = normalize_number(
                        link.inner_text(
                            timeout=3000
                        )
                    )
                
                except Exception:
                    continue

                if (
                    link_text
                    == certificate_no
                ):
                    return (
                        link,
                        visible_numbers
                    )

            return (
                None,
                visible_numbers
            )

        last_error = None
        last_visible_numbers = []

        for attempt in range(
            1,
            4
        ):
            certificate_link, visible_numbers = (
                find_certificate_link()
            )

            last_visible_numbers = (
                visible_numbers
            )

            if certificate_link is None:
                # ASP.NET GridView refresh पूरा होने का wait
                if attempt < 3:
                    page.wait_for_timeout(
                        1200
                    )
                    continue

                break

            try:
                try:
                    certificate_link.scroll_into_view_if_needed(
                        timeout=5000
                    )
                except Exception:
                    pass

                page.wait_for_timeout(
                    300
                )

                if attempt == 1:
                # Normal browser click
                    certificate_link.click(
                        timeout=12000
                    )

                elif attempt == 2:
                # ASP.NET LinkButton JS click
                    certificate_link.evaluate(
                        "element => element.click()"
                    )

                else:
                # Final force click
                    certificate_link.click(
                        force=True,
                        timeout=12000
                    )

                try:
                    page.wait_for_url(
                    "**/UploadSignedDocument.aspx*",
                        timeout=20000
                    )
                except Exception:
                    page.wait_for_timeout(
                        2500
                    )

                current_url = (
                    page.url or ""
                ).lower()

                if "login.aspx" in current_url:
                    raise Exception(
                        "CCTNS session expired."
                    )

                if (
                    DETAIL_PAGE_URL_PART
                    in current_url
                ):
                    page.wait_for_timeout(
                        1000
                    )

                    return page

                last_error = (
                    f"Attempt {attempt}: Detail page नहीं खुली। "
                    f"Current URL: {page.url}"
                )

            except Exception as error:
                last_error = str(
                    error
                )

                current_url = (
                    page.url or ""
                ).lower()

                if "login.aspx" in current_url:
                    raise Exception(
                        "CCTNS session expired."
                    )

            # Detail page खुल चुकी हो, लेकिन click method ने timeout दिया हो
                if (
                    DETAIL_PAGE_URL_PART
                    in current_url
                ):
                    page.wait_for_timeout(
                        1000
                    )

                    return page

            if attempt < 3:
                page.wait_for_timeout(
                    1200
                )

        visible_certificate_numbers = [
            value
            for value in last_visible_numbers
            if re.fullmatch(
                r"\d{10,15}",
                value
            )
        ]

        if (
            certificate_no
            not in visible_certificate_numbers
        ):
            raise Exception(
                f"Certificate {certificate_no} pending list में नहीं मिला। "
                f"GridView में पढ़े गए certificate numbers: "
                f"{visible_certificate_numbers}"
            )

        raise Exception(
            "Signed document detail page नहीं खुला। "
            f"Certificate: {certificate_no}. "
            f"Last error: {last_error}"
        )
    
    # =====================================================
    # Read certificate number from detail page
    # =====================================================

    def read_detail_certificate_no(
        self,
        page
    ):
        """
        Detail page से certificate number कई strategies से पढ़ता है।
        """

    # -------------------------------------------------
    # Method 1: Service Request label के parent/row से
    # -------------------------------------------------

        label_selectors = [
            "text=सेवा अनुरोध सं.",
            "text=सेवा अनुरोध नं.",
            "text=सेवा अनुरोध संख्या",
            "text=Service Request No",
            "text=Service Request Number"
        ]

        for selector in label_selectors:
            try:
                labels = page.locator(
                    selector
                )

                for index in range(
                    labels.count()
                ):
                    label = labels.nth(
                        index
                    )

                    candidates = [
                        label.locator("xpath=.."),
                        label.locator("xpath=../.."),
                        label.locator(
                            "xpath=ancestor::tr[1]"
                        )
                    ]


                    for candidate in candidates:
                        try:
                            text = (
                                candidate.inner_text()
                                or ""
                            )

                            matches = re.findall(
                                r"\b\d{10,15}\b",
                                text
                            )

                            if matches:
                                return matches[0]

                        except Exception:
                            continue

            except Exception:
                continue

    # -------------------------------------------------
    # Method 2: Table cells
    # -------------------------------------------------

        try:
            cells = page.locator(
                "td, th"
            )

            for index in range(
                cells.count()
            ):
                try:
                    text = (
                        cells.nth(index)
                        .inner_text()
                        .strip()
                    )
                except Exception:
                    continue

                matches = re.findall(
                    r"\b\d{10,15}\b",
                    text
                )

                if matches:
                    return matches[0]

        except Exception:
            pass

    # -------------------------------------------------
    # Method 3: Inputs / textareas
    # -------------------------------------------------

        try:
            controls = page.locator(
                "input, textarea"
            )

            for index in range(
                controls.count()
            ):
                control = controls.nth(
                    index
                )

                values = []

                for attribute in (
                    "value",
                    "title",
                    "placeholder",
                    "name",
                    "id"
                ):
                    try:
                        value = (
                            control.get_attribute(
                                attribute
                            )
                            or ""
                        )

                        values.append(
                            value
                        )

                    except Exception:
                        continue

                combined = " ".join(
                    values
                )

                matches = re.findall(
                    r"\b\d{10,15}\b",
                    combined
                )

                if matches:
                    return matches[0]

        except Exception:
            pass

    # -------------------------------------------------
    # Method 4: Hidden inputs
    # -------------------------------------------------

        try:
            hidden_inputs = page.locator(
                "input[type='hidden']"
            )

            for index in range(
                hidden_inputs.count()
            ):
                hidden = hidden_inputs.nth(
                    index
                )

                try:
                    value = (
                        hidden.get_attribute(
                            "value"
                        )
                        or ""
                    )
                except Exception:
                    continue

                matches = re.findall(
                    r"\b\d{10,15}\b",
                    value
                )

                if matches:
                    return matches[0]

        except Exception:
            pass

    # -------------------------------------------------
    # Method 5: Full page text
    # -------------------------------------------------

        try:
            body_text = page.locator(
                "body"
            ).inner_text()

            matches = re.findall(
                r"\b\d{10,15}\b",
                body_text
            )

            if matches:
                return matches[0]

        except Exception:
            pass

    # -------------------------------------------------
    # Method 6: Frames
    # -------------------------------------------------

        try:
            for frame in page.frames:
                try:
                    frame_text = frame.locator(
                        "body"
                    ).inner_text()

                    matches = re.findall(
                        r"\b\d{10,15}\b",
                        frame_text
                    )

                    if matches:
                        return matches[0]

                except Exception:
                    continue

        except Exception:
            pass

        return None
    # =====================================================
    # Open upload popup
    # =====================================================

    def open_upload_popup(
        self,
        page
    ):
        search_button = self.find_visible_locator(
            page,
            [
                "input[value='खोजें']",
                "button:has-text('खोजें')",
                "a:has-text('खोजें')",
                "input[type='image'][title*='खोज']",
                "input[type='image'][alt*='खोज']",
                "img[title*='खोज']",
                "img[alt*='खोज']"
            ]
        )

        if search_button is None:
            raise Exception(
                "दस्तावेज खोजें control नहीं मिला।"
            )

        search_button.click()

        page.wait_for_timeout(
            1200
        )

        upload_context = self.get_upload_context(
            page
        )

        if upload_context is None:
            raise Exception(
                "Upload popup context नहीं मिला।"
            )

        file_input = upload_context.locator(
            "input[type='file']"
        ).first

        if (
            file_input.count() == 0
            or not file_input.is_visible()
        ):
            raise Exception(
                "Choose File control नहीं मिला।"
            )

        return upload_context

    # =====================================================
    # Dropdown option helpers
    # =====================================================

    @staticmethod
    def normalize_option_text(
        value
    ):
        value = str(
            value or ""
        )

        value = (
            value
            .replace("।", "")
            .replace(".", "")
            .replace("/", " / ")
        )

        return re.sub(
            r"\s+",
            " ",
            value
        ).strip().lower()

    def get_option_texts(
        self,
        select_box
    ):
        try:
            return [
                str(value).strip()
                for value
                in select_box.locator(
                    "option"
                ).all_text_contents()
            ]

        except Exception:
            return []

    def wait_for_select_options(
        self,
        page,
        select_index,
        minimum_real_options=1,
        timeout_ms=20000
    ):
        """
        ASP.NET postback के बाद fresh dropdown locator और options
        उपलब्ध होने तक wait करता है।
        """

        elapsed = 0
        interval = 500

        while elapsed < timeout_ms:
            upload_context = (
                self.get_upload_context(
                    page
                )
            )

            if upload_context is not None:
                visible_selects = (
                    self.get_visible_selects_from_context(
                        upload_context
                    )
                )

                if (
                    len(visible_selects)
                    > select_index
                ):
                    select_box = visible_selects[
                        select_index
                    ]

                    option_texts = (
                        self.get_option_texts(
                            select_box
                        )
                    )

                    real_options = []

                    for option_text in option_texts:
                        normalized = (
                            self.normalize_option_text(
                                option_text
                            )
                        )

                        if not normalized:
                            continue

                        if (
                            "चयन करें"
                            in normalized
                            or normalized
                            == "चयन"
                            or "select"
                            in normalized
                        ):
                            continue

                        real_options.append(
                            option_text
                        )

                    if (
                        len(real_options)
                        >= minimum_real_options
                    ):
                        return (
                            select_box,
                            option_texts
                        )

            page.wait_for_timeout(
                interval
            )

            elapsed += interval

        raise Exception(
            f"Dropdown {select_index + 1} "
            "के options load नहीं हुए।"
        )

    def select_exact_option(
        self,
        select_box,
        allowed_labels,
        field_description
    ):
        option_texts = (
            self.get_option_texts(
                select_box
            )
        )

        normalized_options = {
            self.normalize_option_text(
                option
            ): option
            for option in option_texts
        }

        for allowed_label in allowed_labels:
            normalized_allowed = (
                self.normalize_option_text(
                    allowed_label
                )
            )

            if (
                normalized_allowed
                not in normalized_options
            ):
                continue

            actual_label = (
                normalized_options[
                    normalized_allowed
                ]
            )

            select_box.select_option(
                label=actual_label
            )

            return actual_label

        raise Exception(
            f"{field_description} option नहीं मिला। "
            f"Available options: {option_texts}"
        )

    # =====================================================
    # Select upload options
    # =====================================================

    def select_upload_options(
        self,
        page,
        message_callback=None
    ):
        # -------------------------------------------------
        # Dropdown 1: रिपोर्ट
        # -------------------------------------------------

        first_select, _ = (
            self.wait_for_select_options(
                page=page,
                select_index=0,
                minimum_real_options=1,
                timeout_ms=20000
            )
        )

        first_selected = (
            self.select_exact_option(
                first_select,
                [
                    "रिपोर्ट"
                ],
                "फाइल प्रकार"
            )
        )

        if message_callback:
            message_callback(
                "फाइल प्रकार selected: "
                f"{first_selected}"
            )

        # ASP.NET dependent dropdown postback wait
        try:
            page.wait_for_load_state(
                "domcontentloaded",
                timeout=15000
            )
        except Exception:
            pass

        page.wait_for_timeout(
            1200
        )

        # -------------------------------------------------
        # Dropdown 2:
        # एसपी/डीसीपी/डीएसपी की संस्तुति
        # -------------------------------------------------

        second_select, _ = (
            self.wait_for_select_options(
                page=page,
                select_index=1,
                minimum_real_options=1,
                timeout_ms=25000
            )
        )

        second_selected = (
            self.select_exact_option(
                second_select,
                [
                    "एसपी/डीसीपी/डीएसपी की संस्तुति",
                    "एस पी/डी सी पी/डी एस पी की संस्तुति",
                    "एसपी / डीसीपी / डीएसपी की संस्तुति",
                    "एस पी / डी सी पी / डी एस पी की संस्तुति",
                    "एसपी/डीसीपी/डीएसपी की रिपोर्ट",
                    "एस पी/डी सी पी/डी एस पी की रिपोर्ट"
                ],
                "रिपोर्ट उप प्रकार"
            )
        )

        if message_callback:
            message_callback(
                "रिपोर्ट उप प्रकार selected: "
                f"{second_selected}"
            )

        try:
            page.wait_for_load_state(
                "domcontentloaded",
                timeout=15000
            )
        except Exception:
            pass

        page.wait_for_timeout(
            1000
        )

        # -------------------------------------------------
        # Dropdown 3: हिंदी
        # -------------------------------------------------

        third_select, _ = (
            self.wait_for_select_options(
                page=page,
                select_index=2,
                minimum_real_options=1,
                timeout_ms=20000
            )
        )

        third_selected = (
            self.select_exact_option(
                third_select,
                [
                    "हिंदी",
                    "हिन्दी"
                ],
                "भाषा"
            )
        )

        if message_callback:
            message_callback(
                "भाषा selected: "
                f"{third_selected}"
            )

        return {
            "file_type": first_selected,
            "report_type": second_selected,
            "language": third_selected
        }

    # =====================================================
    # Certificate verification
    # =====================================================

    def validate_certificate_match(
        self,
        list_certificate,
        detail_certificate,
        signed_file
    ):
        list_certificate = str(
            list_certificate
        ).strip()

        detail_certificate = str(
            detail_certificate
        ).strip()

        file_match = re.fullmatch(
            r"(\d{10,15})_sign\.pdf",
            signed_file.name,
            flags=re.IGNORECASE
        )

        if not file_match:
            raise Exception(
                "Signed PDF naming pattern गलत है: "
                f"{signed_file.name}"
            )

        file_certificate = (
            file_match.group(1)
        )

        if (
            list_certificate
            != detail_certificate
        ):
            raise Exception(
                "Certificate mismatch: "
                f"List={list_certificate}, "
                f"Detail={detail_certificate}"
            )

        if (
            list_certificate
            != file_certificate
        ):
            raise Exception(
                "Certificate mismatch: "
                f"List={list_certificate}, "
                f"File={file_certificate}"
            )

        return {
            "list_certificate": list_certificate,
            "detail_certificate": detail_certificate,
            "file_certificate": file_certificate
        }

    # =====================================================
    # Choose and verify signed PDF
    # =====================================================

    def choose_and_verify_signed_file(
        self,
        page,
        signed_file
    ):
        upload_context = self.get_upload_context(
            page
        )

        if upload_context is None:
            raise Exception(
                "Options select होने के बाद "
                "upload popup नहीं मिला।"
            )

        file_input = upload_context.locator(
            "input[type='file']"
        ).first

        if file_input.count() == 0:
            raise Exception(
                "Options select होने के बाद "
                "Choose File control नहीं मिला।"
            )

        file_input.set_input_files(
            str(signed_file)
        )

        input_value = ""

        try:
            input_value = (
                file_input.input_value()
                or ""
            )

        except Exception:
            pass

        if (
            signed_file.name.lower()
            not in input_value.lower()
        ):
            raise Exception(
                "Choose File में सही signed PDF "
                "select नहीं हुई। "
                f"Expected: {signed_file.name}, "
                f"Input value: {input_value}"
            )

        return True

    # =====================================================
    # Close upload popup
    # =====================================================

    def close_upload_popup(
        self,
        page,
        message_callback=None
    ):
        """
        Upload popup का बंद करें button normal click से न चले,
        तो JavaScript click का उपयोग करता है।
        """

        selectors = [
            "input[value='बंद करें']",
            "input[value*='बंद']",
            "button:has-text('बंद करें')",
            "a:has-text('बंद करें')"
        ]

    # Main page और frames दोनों check करें
        contexts = [page]

        try:
            contexts.extend(
                page.frames
            )
        except Exception:
            pass

        for context in contexts:
            for selector in selectors:
                try:
                    locator = context.locator(
                        selector
                    ).first

                    if locator.count() == 0:
                        continue

                # पहले normal force click
                    try:
                        locator.click(
                            force=True,
                            timeout=5000
                        )

                    except Exception:
                    # Visibility की आवश्यकता के बिना JS click
                        locator.evaluate(
                            "element => element.click()"
                        )

                    page.wait_for_timeout(
                        1000
                    )

                # File input गायब होने पर popup बंद माना जाएगा
                    upload_context = (
                        self.get_upload_context(
                            page
                        )
                    )

                    if upload_context is None:
                        if message_callback:
                            message_callback(
                                "Upload popup closed successfully."
                            )

                        return True

                except Exception:
                    continue

    # अंतिम fallback: visible modal को JavaScript से hide नहीं करेंगे,
    # क्योंकि उससे portal state गलत हो सकती है।
        if message_callback:
            message_callback(
                "Upload popup का बंद करें button execute नहीं हुआ।"
            )

        return False
    
    def scan_upload_controls(
        self,
        page,
        message_callback=None
    ):
        """
        Upload popup के उपयोगी controls को CVAS log में दिखाता है।
        Upload button पर click नहीं करता।
        """

        def write_log(message):
            self.log(message)

            if message_callback:
                message_callback(message)

        write_log(
            "========== UPLOAD CONTROL SCAN START =========="
        )

        contexts = [
            ("MAIN PAGE", page)
        ]

        try:
            for frame_index, frame in enumerate(
                page.frames
            ):
                if frame == page.main_frame:
                    continue

                contexts.append(
                    (
                        f"FRAME-{frame_index}",
                        frame
                    )
                )

        except Exception:
            pass

        useful_count = 0

        for context_name, context in contexts:
            try:
                controls = context.locator(
                    "input, button, a"
                )

                total_controls = controls.count()

            except Exception as error:
                write_log(
                    f"{context_name}: "
                    f"control scan failed: {error}"
                )
                continue

            for control_index in range(
                total_controls
            ):
                control = controls.nth(
                    control_index
                )

                try:
                    tag_name = (
                        control.evaluate(
                            "element => element.tagName"
                        )
                        or ""
                    ).upper()
                except Exception:
                    tag_name = ""

                try:
                    text_value = (
                        control.inner_text(
                            timeout=1000
                        )
                        or ""
                    ).strip()
                except Exception:
                    text_value = ""

                try:
                    value = (
                        control.get_attribute(
                            "value"
                        )
                        or ""
                    ).strip()
                except Exception:
                    value = ""

                try:
                    control_id = (
                        control.get_attribute(
                            "id"
                        )
                        or ""
                    )
                except Exception:
                    control_id = ""

                try:
                    control_name = (
                        control.get_attribute(
                            "name"
                        )
                        or ""
                    )
                except Exception:
                    control_name = ""

                try:
                    input_type = (
                        control.get_attribute(
                            "type"
                        )
                        or ""
                    )
                except Exception:
                    input_type = ""

                try:
                    onclick = (
                        control.get_attribute(
                            "onclick"
                        )
                        or ""
                    )
                except Exception:
                    onclick = ""

                try:
                    href = (
                        control.get_attribute(
                            "href"
                        )
                        or ""
                    )
                except Exception:
                    href = ""

                combined_text = (
                    f"{text_value} "
                    f"{value} "
                    f"{control_id} "
                    f"{control_name} "
                    f"{onclick} "
                    f"{href} "
                    f"{input_type}"
                ).lower()

                useful_keywords = [
                    "अपलोड",
                    "upload",
                    "submit",
                    "__dopostback",
                    "btnupload",
                    "fileupload"
                ]

                if not any(
                    keyword in combined_text
                    for keyword in useful_keywords
                ):
                    continue

                useful_count += 1

                write_log(
                    "UPLOAD_CONTROL | "
                    f"CONTEXT={context_name!r} | "
                    f"TAG={tag_name!r} | "
                    f"TYPE={input_type!r} | "
                    f"TEXT={text_value!r} | "
                    f"VALUE={value!r} | "
                    f"ID={control_id!r} | "
                    f"NAME={control_name!r} | "
                    f"ONCLICK={onclick!r} | "
                    f"HREF={href!r}"
                )

        write_log(
            f"Useful upload controls found: "
            f"{useful_count}"
        )

        write_log(
            "========== UPLOAD CONTROL SCAN END =========="
        )
    def click_upload_button(
        self,
        page
    ):
        """
        Exact CCTNS upload submit button click करता है।
        """

        upload_button = page.locator(
            "#ContentPlaceHolder1_ucFileUploadSigned_btnUploadFile"
        ).first

        if upload_button.count() == 0:
            raise Exception(
                "Exact Upload button नहीं मिला।"
            )

        try:
            if not upload_button.is_visible():
                raise Exception(
                    "Upload button visible नहीं है।"
                )
        except Exception:
            pass

        upload_button.click(
            timeout=30000
        )

        return True
    
    def wait_for_upload_result(
        self,
        page,
        certificate_no,
        timeout_ms=60000
    ):
        """
        Upload click के बाद success/error result detect करता है।
        """

        elapsed = 0
        interval = 1000

        success_keywords = [
            "सफलतापूर्वक अपलोड",
            "दस्तावेज सफलतापूर्वक",
            "फाइल सफलतापूर्वक",
            "successfully uploaded",
            "upload successful"
        ]   

        error_keywords = [
            "अपलोड विफल",
            "त्रुटि",
            "invalid file",
            "upload failed",
            "error"
        ]

        while elapsed < timeout_ms:
            try:
                current_url = (
                    page.url or ""
                ).lower()

                if "login.aspx" in current_url:
                    raise Exception(
                        "Upload के दौरान CCTNS session expire हो गया।"
                    )

                body_text = (
                    page.locator("body")
                    .inner_text()
                    .lower()
                )

                for keyword in success_keywords:
                    if keyword.lower() in body_text:
                        return {
                            "success": True,
                            "message": keyword
                        }

                for keyword in error_keywords:
                    if keyword.lower() in body_text:
                        return {
                            "success": False,
                            "message": keyword
                        }

            # Upload सफल होने पर popup/file-input गायब हो सकती है
                upload_context = self.get_upload_context(
                    page
                )

                if upload_context is None:
                    return {
                        "success": True,
                        "message": (
                            "Upload form closed after submit."
                        )
                    }

            except Exception as error:
                if (
                    "session expire"
                    in str(error).lower()
                ):
                    raise

            page.wait_for_timeout(
                interval
            )

            elapsed += interval

        raise Exception(
            f"{certificate_no}: Upload result timeout."
        )

    # =====================================================
    # Dry-run workflow
    # =====================================================

    def run_dry_test(
        self,
        progress_callback=None,
        message_callback=None,
        error_callback=None,
        max_records=None
    ):
        """
        सुरक्षित Dry Test:

        1. Exact pending list खोलता है।
        2. Certificate detail खोलता है।
        3. List/Detail/File certificate match करता है।
        4. रिपोर्ट select करता है।
        5. एसपी/डीसीपी/डीएसपी की संस्तुति select करता है।
        6. हिंदी select करता है।
        7. Signed PDF Choose File में लगाता है।
        8. Upload button click नहीं करता।
        9. अगले certificate पर जाता है।
        """

        self.stop_requested = False

        signed_files = (
            self.get_signed_files()
        )

        if max_records is not None:
            signed_files = signed_files[
                :int(max_records)
            ]

        total = len(
            signed_files
        )

        if total == 0:
            raise Exception(
                "Dry test के लिए signed PDFs नहीं मिलीं।"
            )

        verified = 0
        failed = 0
        not_found = 0

        for index, item in enumerate(
            signed_files,
            start=1
        ):
            if self.stop_requested:
                if message_callback:
                    message_callback(
                        "Dry test stopped by user."
                    )
                break

            certificate_no = str(
                item["certificate_no"]
            ).strip()

            signed_file = Path(
                item["path"]
            )

            page = None

            try:
                # हर certificate से पहले exact list खुलेगी
                page = self.reopen_pending_list(
                    message_callback=(
                        message_callback
                    )
                )

                if message_callback:
                    message_callback(
                        f"TEST {index}/{total}: "
                        f"{certificate_no}"
                    )

                self.open_certificate_record(
                    page,
                    certificate_no
                )

                detail_certificate = (
                    self.read_detail_certificate_no(
                        page
                    )
                )

                if not detail_certificate:
                    raise Exception(
                        "Detail page पर certificate "
                        "number नहीं मिला।"
                    )

                validation = (
                    self.validate_certificate_match(
                        list_certificate=(
                            certificate_no
                        ),
                        detail_certificate=(
                            detail_certificate
                        ),
                        signed_file=signed_file
                    )
                )

                self.open_upload_popup(
                    page
                )

                selected_options = (
                    self.select_upload_options(
                        page,
                        message_callback=(
                            message_callback
                        )
                    )
                )

                self.choose_and_verify_signed_file(
                    page=page,
                    signed_file=signed_file
                )
                self.scan_upload_controls(
                    page,
                    message_callback=message_callback
                )
                verified += 1

                if message_callback:
                    message_callback(
                        "VERIFIED | "
                        f"List={validation['list_certificate']} | "
                        f"Detail={validation['detail_certificate']} | "
                        f"File={validation['file_certificate']} | "
                        f"Type={selected_options['file_type']} | "
                        f"Report={selected_options['report_type']} | "
                        f"Language={selected_options['language']} | "
                        "Upload button NOT clicked"
                    )

                # Safety: Upload button click नहीं करना है
                page.wait_for_timeout(
                    800
                )

                page = self.restore_pending_list_after_dry_test(
                    page=page,
                    message_callback=message_callback
                )

            except Exception as error:
                failed += 1

                error_message = str(
                    error
                )

                if (
                    "pending list में नहीं मिला"
                    in error_message.lower()
                ):
                    not_found += 1

                if error_callback:
                    error_callback(
                        f"{certificate_no}: "
                        f"{error_message}"
                    )

                try:
                    if page is not None:
                        self.close_upload_popup(
                            page,
                            message_callback=message_callback
                        )
                except Exception:
                    pass

                if (
                    "session expire"
                    in error_message.lower()
                    or "session expired"
                    in error_message.lower()
                ):
                    if error_callback:
                        error_callback(
                            "CCTNS session समाप्त है। "
                            "बाकी records process नहीं किए गए।"
                        )

                    break

            if progress_callback:
                progress_callback(
                    int(
                        (index / total)
                        * 100
                    )
                )

            time.sleep(
                1
            )

        return {
            "total": total,
            "verified": verified,
            "failed": failed,
            "not_found": not_found,
            "uploaded": 0
        }

    def run_single_upload_test(
        self,
        progress_callback=None,
        message_callback=None,
        error_callback=None
    ):
        """
        केवल पहली signed PDF का वास्तविक upload test करता है।
        """

        signed_files = self.get_signed_files()

        if not signed_files:
            raise Exception(
                "Signed PDF नहीं मिली।"
            )

        item = signed_files[0]

        certificate_no = str(
            item["certificate_no"]
        ).strip()

        signed_file = Path(
            item["path"]
        )

        page = self.reopen_pending_list(
            message_callback=message_callback
        )

        if message_callback:
            message_callback(
                f"SINGLE UPLOAD TEST: {certificate_no}"
            )

        self.open_certificate_record(
            page,
            certificate_no
        )

        detail_certificate = (
            self.read_detail_certificate_no(
                page
            )
        )

        validation = self.validate_certificate_match(
            list_certificate=certificate_no,
            detail_certificate=detail_certificate,
            signed_file=signed_file
        )

        self.open_upload_popup(
            page
        )

        selected_options = self.select_upload_options(
            page,
            message_callback=message_callback
        )

        self.choose_and_verify_signed_file(
            page=page,
            signed_file=signed_file
        )

        if message_callback:
            message_callback(
                "FINAL CHECK PASSED | "
                f"List={validation['list_certificate']} | "
                f"Detail={validation['detail_certificate']} | "
                f"File={validation['file_certificate']} | "
                f"Type={selected_options['file_type']} | "
                f"Report={selected_options['report_type']} | "
                f"Language={selected_options['language']}"
            )

            message_callback(
                "Clicking exact Upload button..."
            )

        

        self.click_upload_button(
            page
        )

        result = self.wait_for_upload_result(
            page=page,
            certificate_no=certificate_no
        )

        if not result["success"]:
            raise Exception(
                f"Upload failed: {result['message']}"
            )

        if message_callback:
            message_callback(
                f"UPLOAD SUCCESS: {certificate_no}"
            )

        return {
            "certificate_no": certificate_no,
            "uploaded": 1,
            "message": result["message"]
        }

    def get_signed_file_for_job(
        self,
        job
    ):
        certificate_no = str(
            job["certificate_no"]
        ).strip()

    # Database में सही path मौजूद हो
        database_path = str(
            job.get("signed_pdf_path")
            or ""
        ).strip()

        if database_path:
            signed_file = Path(
                database_path
            )

            if (
                signed_file.exists()
                and signed_file.stat().st_size >= 5000
            ):
                return signed_file

    # Fallback: SIGNED_PDF folder
        signed_file = (
            self.signed_dir
            / f"{certificate_no}_sign.pdf"
        )

        if not signed_file.exists():
            raise Exception(
                f"Signed PDF नहीं मिली: {signed_file}"
            )

        if signed_file.stat().st_size < 5000:
            raise Exception(
                f"Signed PDF corrupt/छोटी है: {signed_file.name}"
            )

        return signed_file
    def certificate_exists_in_pending_list(
        self,
        page,
        certificate_no
    ):
        certificate_no = str(
            certificate_no
        ).strip()

        try:
            links = page.locator(
                "a[id*='lnkServiceRequestNo']"
            )

            for index in range(
                links.count()
            ):
                try:
                    value = (
                        links.nth(index)
                        .inner_text()
                        .replace("\xa0", "")
                        .strip()
                    )

                    value = re.sub(
                        r"\s+",
                        "",
                        value
                    )

                    if value == certificate_no:
                        return True

                except Exception:
                    continue

        except Exception:
            pass

        return False
    
    def restore_pending_list_after_upload(
        self,
        page,
        message_callback=None
    ):
        if message_callback:
            message_callback(
                "Opening pending list for portal verification..."
            )

        try:
            page.evaluate(
                """
                url => {
                    window.location.href = url;
                }
                """,
                PENDING_LIST_URL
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

        except Exception as error:
            raise Exception(
                f"Pending list restore failed: {error}"
            )

        current_url = (
            page.url or ""
        ).lower()

        if "login.aspx" in current_url:
            raise Exception(
                "Portal verification के समय CCTNS session expired."
            )

        if PENDING_LIST_URL_PART not in current_url:
            raise Exception(
                "Pending list verification page नहीं खुली। "
                f"Current URL: {page.url}"
            )

        try:
            self.vpn_navigator.set_records_per_page_50(
                page
            )
        except Exception:
            pass

        return page
    
    def run_bulk_upload(
        self,
        progress_callback=None,
        message_callback=None,
        error_callback=None,
        max_retry=3
    ):
        """
        केवल Signed और अभी तक Upload न हुई jobs process करता है।

        Upload success तभी मानी जाएगी जब:
        1. Exact upload button submit हो।
        2. Upload form/result success मिले।
        3. Certificate pending list से हट जाए।
        """

        self.stop_requested = False

        reset_count = (
            self.database
            .reset_failed_upload_jobs()
        )

        if message_callback:
            message_callback(
                f"Failed upload jobs reset: {reset_count}"
            )

        jobs = (
            self.database
            .get_pending_upload_jobs(
                max_retry=max_retry,
                as_dict=True
            )
        )
        
        total = len(jobs)

        if total == 0:
            return {
                "total": 0,
                "uploaded": 0,
                "failed": 0,
                "skipped": 0,
                "verified": 0
            }

        uploaded = 0
        failed = 0
        skipped = 0
        portal_verified = 0

        if message_callback:
            message_callback(
                f"Bulk upload jobs ready: {total}"
            )

        for index, job in enumerate(
            jobs,
            start=1
        ):
            if self.stop_requested:
                if message_callback:
                    message_callback(
                        "Bulk upload stopped by user."
                    )
                break

            job_id = job["id"]

            certificate_no = str(
                job["certificate_no"]
            ).strip()

            try:
                signed_file = (
                    self.get_signed_file_for_job(
                        job
                    )
                )

                if message_callback:
                    message_callback(
                        f"UPLOAD {index}/{total}: "
                        f"{certificate_no}"
                    )

            # Exact pending list
                page = self.reopen_pending_list(
                    message_callback=message_callback
                )

            # Record open
                self.open_certificate_record(
                    page,
                    certificate_no
                )
            

                detail_certificate = (
                    self.read_detail_certificate_no(
                        page
                    )
                )

                if not detail_certificate:
                    raise Exception(
                        "Detail page पर certificate number नहीं मिला।"
                    )

                validation = (
                    self.validate_certificate_match(
                        list_certificate=certificate_no,
                        detail_certificate=detail_certificate,
                        signed_file=signed_file
                    )   
                )

            # Upload form
                self.open_upload_popup(
                    page
                )

                options = (
                    self.select_upload_options(
                        page,
                        message_callback=message_callback
                    )
                )

                self.choose_and_verify_signed_file(
                    page=page,
                    signed_file=signed_file
                )

                if message_callback:
                    message_callback(
                        "FINAL CHECK PASSED | "
                        f"List={validation['list_certificate']} | "
                        f"Detail={validation['detail_certificate']} | "
                        f"File={validation['file_certificate']} | "
                        f"Type={options['file_type']} | "
                        f"Report={options['report_type']} | "
                        f"Language={options['language']}"
                    )

                    message_callback(
                        f"Uploading: {certificate_no}"
                    )

                # Exact submit
                self.click_upload_button(
                    page
                )

                result = self.wait_for_upload_result(
                    page=page,
                    certificate_no=certificate_no,
                    timeout_ms=60000
                )

                if not result.get("success"):
                    raise Exception(
                        "Portal upload failed: "
                        f"{result.get('message', '')}"
                    )

                # Pending list पर वापस जाकर verify
                page = (
                    self.restore_pending_list_after_upload(
                        page=page,
                        message_callback=message_callback
                    )
                )

                still_pending = (
                    self.certificate_exists_in_pending_list(
                        page,
                        certificate_no
                    )
                )

                if still_pending:
                    raise Exception(
                        "Upload submit हुआ, लेकिन certificate "
                        "अभी भी pending list में मौजूद है।"
                    )

                portal_verified += 1

                self.database.mark_upload_completed(
                    job_id=job_id,
                    remarks=(
                        "Portal upload completed and "
                        "pending-list absence verified"
                    )
                )

                uploaded += 1

                if message_callback:
                    message_callback(
                        f"UPLOAD VERIFIED: {certificate_no}"
                    )

            except Exception as error:
                failed += 1

                error_message = str(
                    error
                )

                self.database.mark_upload_failed(
                    job_id=job_id,
                    remarks=error_message
                )

                if error_callback:
                    error_callback(
                        f"{certificate_no}: {error_message}"
                    )

                # Session खत्म होने पर बाकी records process नहीं होंगे
                if (
                    "session expired"
                    in error_message.lower()
                    or "session expire"
                    in error_message.lower()
                ):
                    if error_callback:
                        error_callback(
                            "CCTNS session समाप्त है। "
                            "बाकी jobs अगली run में resume होंगी।"
                        )
                    break

            # अगली job से पहले pending list restore का प्रयास
            try:
                current_page = self.get_cctns_page()

                self.restore_pending_list_after_upload(
                    page=current_page,
                    message_callback=message_callback
                )

            except Exception:
                pass

            if progress_callback:
                progress_callback(
                    int(
                        (index / total) * 100
                    )
                )

            time.sleep(
                1.5
            )

        if message_callback:
            message_callback(
                "Bulk upload completed. "
                f"Total: {total}, "
                f"Uploaded: {uploaded}, "
                f"Portal Verified: {portal_verified}, "
                f"Failed: {failed}, "
                f"Skipped: {skipped}"
            )

        return {
            "total": total,
            "uploaded": uploaded,
            "verified": portal_verified,
            "failed": failed,
            "skipped": skipped
        }
    # =====================================================
    # Stop
    # =====================================================

    def stop(self):
        self.stop_requested = True