import time
from pathlib import Path


HOME_URL = "https://ts.uppolice.gov.in/Certificate_v2/Home.aspx"


class DownloadManager:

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

        self.download_dir = Path(
            self.config.download_path
        )

        self.download_dir.mkdir(
            parents=True,
            exist_ok=True
        )

    def log(self, message):
        if self.logger:
            self.logger.info(str(message))

    def download_pending_jobs(
        self,
        batch_id,
        progress_callback=None,
        message_callback=None,
        error_callback=None
    ):
        page = self.browser_manager.get_page()

        if page is None:
            raise Exception("Browser not started.")

        try:
            page.goto(
                HOME_URL,
                wait_until="domcontentloaded",
                timeout=20000
            )
        except Exception:
            pass

        jobs = self.database.get_jobs_by_status(
            batch_id=batch_id,
            field_name="download_status",
            status="Pending",
            as_dict=True
        )

        total = len(jobs)
        downloaded = 0
        failed = 0

        if total == 0:
            return {
                "total": 0,
                "downloaded": 0,
                "failed": 0
            }

        for index, job in enumerate(jobs, start=1):
            job_id = job["id"]
            cert_no = str(
                job["certificate_no"]
            ).strip()

            try:
                if message_callback:
                    message_callback(
                        f"Downloading CVR Hindi: {cert_no}"
                    )

                pdf_path = self.download_hindi_certificate(
                    page,
                    cert_no
                )

                self.database.mark_downloaded(
                    job_id=job_id,
                    pdf_name=pdf_path.name,
                    pdf_path=str(pdf_path)
                )

                downloaded += 1

                if message_callback:
                    message_callback(
                        f"{cert_no}: Downloaded successfully"
                    )

            except Exception as error:
                failed += 1

                error_message = str(error)

                self.database.mark_failed(
                    job_id=job_id,
                    field_name="download_status",
                    remarks=error_message
                )

                if error_callback:
                    error_callback(
                        f"{cert_no}: {error_message}"
                    )

            if progress_callback:
                progress_callback(
                    int((index / total) * 100)
                )

            # Portal पर लगातार बहुत तेज request न भेजें
            time.sleep(0.8)

        return {
            "total": total,
            "downloaded": downloaded,
            "failed": failed
        }

    def download_hindi_certificate(
        self,
        page,
        certificate_no
    ):
        certificate_no = str(
            certificate_no
        ).strip()

        if not certificate_no:
            raise Exception(
                "Blank certificate number."
            )

        output_file = (
            self.download_dir /
            f"{certificate_no}.pdf"
        )

        max_attempts = 3
        last_error = None

        for attempt in range(
            1,
            max_attempts + 1
        ):
            try:
                # Fresh Home page और fresh ASP.NET tokens
                try:
                    page.goto(
                        HOME_URL,
                        wait_until="domcontentloaded",
                        timeout=30000
                    )
                except Exception as navigation_error:
                    if self.logger:
                        self.logger.warning(
                            f"{certificate_no}: "
                            f"Home page load warning: "
                            f"{navigation_error}"
                        )

                first_input = page.locator(
                    "input[name='txtCHARNUM']"
                ).first

                if first_input.count() == 0:
                    first_input = page.locator(
                        "input[type='text']"
                    ).nth(0)

                first_input.wait_for(
                    state="visible",
                    timeout=15000
                )

                # Browser पर current certificate दिखाएँ
                first_input.fill("")
                first_input.fill(
                    certificate_no
                )

                page.wait_for_timeout(400)

                form_data = self.get_form_data(
                    page,
                    certificate_no
                )

                response = (
                    page.context.request.post(
                        HOME_URL,
                        form=form_data,
                        headers={
                            "Referer": HOME_URL,
                            "Origin": (
                                "https://ts.uppolice.gov.in"
                            ),
                            "Accept": "*/*"
                        },
                        timeout=90000
                    )
                )

                if not response.ok:
                    raise Exception(
                        "Portal returned HTTP "
                        f"{response.status}"
                    )

                response_headers = (
                    response.headers
                )

                content_type = (
                    response_headers.get(
                        "content-type",
                        ""
                    ).lower()
                )

                content_disposition = (
                    response_headers.get(
                        "content-disposition",
                        ""
                    ).lower()
                )

                data = response.body()

                text_content = ""

                try:
                    text_content = data.decode(
                        "utf-8",
                        errors="ignore"
                    )
                except Exception:
                    text_content = ""

                if (
                    "Invalid Character Sr Num"
                    in text_content
                ):
                    raise Exception(
                        "Invalid Character Sr Num"
                    )

                if (
                    "login.aspx"
                    in response.url.lower()
                ):
                    raise Exception(
                        "Portal session expired. "
                        "Please login again."
                    )

                is_pdf = (
                    data[:5] == b"%PDF-"
                    or "application/pdf"
                    in content_type
                    or ".pdf"
                    in content_disposition
                )

                if not is_pdf:
                    raise Exception(
                        "Portal did not return PDF data."
                    )

                if len(data) < 5000:
                    raise Exception(
                        "PDF response too small: "
                        f"{len(data)} bytes"
                    )

                with open(
                    output_file,
                    "wb"
                ) as file:
                    file.write(data)

                if not output_file.exists():
                    raise Exception(
                        "PDF file was not saved."
                    )

                if (
                    output_file.stat().st_size
                    < 5000
                ):
                    try:
                        output_file.unlink()
                    except Exception:
                        pass

                    raise Exception(
                        "Saved PDF is corrupt."
                    )

                return output_file

            except Exception as error:
                last_error = error
                error_message = str(error)

                # Invalid certificate पर retry नहीं
                if (
                    "Invalid Character Sr Num"
                    in error_message
                ):
                    raise Exception(
                        "Invalid Character Sr Num"
                    )

                # Login/session issue पर भी retry नहीं
                if (
                    "session expired"
                    in error_message.lower()
                ):
                    raise Exception(
                        error_message
                    )

                if self.logger:
                    self.logger.warning(
                        f"{certificate_no}: "
                        f"Attempt {attempt}/"
                        f"{max_attempts} failed: "
                        f"{error_message}"
                    )

                if attempt < max_attempts:
                    # Attempt 1 के बाद 3 sec,
                    # Attempt 2 के बाद 6 sec
                    time.sleep(
                        attempt * 3
                    )

                    try:
                        page.reload(
                            wait_until=(
                                "domcontentloaded"
                            ),
                            timeout=30000
                        )
                    except Exception:
                        pass

        raise Exception(
            "Download failed after "
            f"{max_attempts} attempts: "
            f"{last_error}"
        )

    def get_form_data(
        self,
        page,
        certificate_no
    ):
        def get_value(selector):
            try:
                return (
                    page.locator(
                        selector
                    )
                    .first
                    .input_value()
                )
            except Exception:
                return ""

        viewstate = get_value(
            "input[name='__VIEWSTATE']"
        )

        viewstate_generator = get_value(
            "input[name='__VIEWSTATEGENERATOR']"
        )

        event_validation = get_value(
            "input[name='__EVENTVALIDATION']"
        )

        if not viewstate:
            raise Exception(
                "__VIEWSTATE not found. "
                "Login/session may be expired."
            )

        if not event_validation:
            raise Exception(
                "__EVENTVALIDATION not found. "
                "Login/session may be expired."
            )

        return {
            "__EVENTTARGET": "",
            "__EVENTARGUMENT": "",
            "__VIEWSTATE": viewstate,
            "__VIEWSTATEGENERATOR": (
                viewstate_generator
            ),
            "__EVENTVALIDATION": (
                event_validation
            ),
            "txtCHARNUM": certificate_no,
            "btn": "Download-Hin",
            "txtCHRFORPRINT": ""
        }