VISVESVARAYA TECHNOLOGICAL UNIVERSITY

BELAGAVI-590018

A MINI PROJECT REPORT ON

IRIS-BASED SECURE AUTHENTICATION SYSTEM FOR WEB APPLICATIONS

Submitted in partial fulfilment of the requirements for the award of the degree of

BACHELOR OF ENGINEERING

IN

COMPUTER SCIENCE AND ENGINEERING

Submitted By

Not available

Not available

Not available

Not available

Under the Guidance of

Not available

Assistant Professor

Department of Computer Science & Engineering

P.A. COLLEGE OF ENGINEERING

(Affiliated to Visvesvaraya Technological University & Recognized by AICTE) Near Mangalore University, MANGALORE – 574153, KARNATAKA

2025-26

---

## CERTIFICATE

P. A. COLLEGE OF ENGINEERING

(Affiliated to Visvesvaraya Technological University and Approved by AICTE)

Near Mangalore University, Mangalore -574 153.

Department of Computer Science and Engineering

CERTIFICATE

This is to certify that Not available, USN Not available, Not available, USN Not available, Not available, USN Not available and Not available, USN Not available, has successfully completed the mini project entitled “IRIS-BASED SECURE AUTHENTICATION SYSTEM FOR WEB APPLICATIONS” as a partial fulfilment of the requirement of 5th semester mini project (BCS586) in Department of Computer Science & Engineering of the Visvesvaraya Technological University, Belagavi, during the year 2025-26.

Name & Signature of the Guide     Name & Signature of the Project Coordinator’s

Not available            Not available

Signature of HOD

Not available

EXTERNAL VIVA

Name of the Examiners        Signature with date

1. Not available

2. Not available

---

## DECLARATION

P. A. COLLEGE OF ENGINEERING

(Affiliated to Visvesvaraya Technological University and Approved by AICTE)

Near Mangalore University, Mangalore -574 153.

Department of Computer Science and Engineering

DECLARATION

We, students of Fifth Semester, B.E, in the Department of Computer Science and Engineering, P.A. College of Engineering, Mangalore declare that the project entitled IRIS-BASED SECURE AUTHENTICATION SYSTEM FOR WEB APPLICATIONS been carried out by us and submitted in partial fulfilment of the course requirements for the award of degree in Bachelor of Engineering in Computer Science and Engineering of Visvesvaraya Technological University, Belagavi during the academic year 2025-26.

The matter embodied in this report submitted has not been presented to any other University (or) Institution for the award of any Degree (or) Diploma.

Not available

Not available

Not available

Not available

Department of Computer Science and Engineering

P.A. College of Engineering

Mangalore -574153

Date: Not available

Place: Mangalore

---

## ABSTRACT

Password-based authentication can be affected by weak, reused, shared, or stolen passwords. This mini project demonstrates a web login flow that uses iris features as the primary biometric verification step instead of relying on a conventional username/password login alone. A registered user opens the login page, allows camera access or uploads an eye image, captures the eye image, and the system compares extracted features with that account's enrolled template. Access to a protected dashboard is granted only after successful verification, and mismatch, poor image quality, missing template, unknown account, or processing error fails closed.

The application is built with Django, Python, OpenCV, NumPy, SQLite, HTML, CSS, and JavaScript. The supplied `iris_extract.py` pipeline is reused: eye detection, pupil and iris boundary estimation, Daugman-style rubber-sheet normalization to a 64×512 polar image, CLAHE enhancement, Gabor-based binary feature encoding (`gabor-eye-crop-v2`), and masked Hamming-distance comparison. The stored template is versioned and includes the code, mask, shape, dtype, encoding version, status, and optional facial descriptors. Upload validation, CSRF protection, bounded rate limiting, server-side authorization, and in-memory processing protect the flow.

The repository provides a repeatable evaluation suite that generates a multi-session synthetic cohort and reports genuine/impostor comparisons, threshold selection, FAR, FRR, EER, and latency. The project does not claim 100% accuracy and does not provide liveness or presentation-attack detection. Real-world performance depends on camera quality, lighting, segmentation, and threshold choice.

---

## ACKNOWLEDGEMENT

The successful completion of any task would be incomplete without mentioning the people who made it possible. We express our gratitude to all who supported this mini project.

We would thank our mini project guide Not available, Department of Computer Science & Engineering, P. A. College of Engineering, Mangalore, for immense support in helping and guiding us in completion of our work.

We hereby thank our mini project coordinator’s Not available and Not available, Department of Computer Science & Engineering, P. A. College of Engineering, Mangalore, for their guidance, advice, inspiration and unconditional support which helped us complete this mini project successfully.

We thank our HOD Not available, Department of Computer Science & Engineering, P. A. College of Engineering, Mangalore, for being a source of inspiration and being a helping hand whenever required.

We would also like to thank Not available, Principal, P. A. College of Engineering, Mangalore, for immense support throughout the course of the project.

We are also grateful to the Department of Computer Science and Engineering and our institution P.A. College of Engineering for imparting us the knowledge with which we could do our best. We thank the whole teaching and non-teaching staff of the Computer Science and Engineering department for their help and support rendered throughout the course of the project.

We acknowledge the OpenCV, Django, NumPy, and OpenCV Zoo communities for the open-source libraries and MIT-licensed YuNet and SFace models used in this prototype.

Not available

Not available

Not available

Not available

---

## TABLE OF CONTENTS

| Contents | Page No. |
|---|---:|
| 1. INTRODUCTION | 8 |
| 1.1 Overview | 8 |
| 1.2 Introduction | 8 |
| 1.3 Literature Survey | 8 |
| 1.4 Problem Statement | 9 |
| 1.6 Proposed System | 10 |
| 2.SOFTWARE REQUIREMENTS SPECIFICATION | 11 |
| 2.1 Specific Requirements | 11 |
| 2.2 User Characteristics | 11 |
| 2.3 General Constraints | 11 |
| 2.4 Assumptions and Dependencies | 12 |
| 2.5 Functional Requirements | 13 |
| 2.5.1 User Module | 13 |
| 2.5.2 Admin Module | 13 |
| 2.6 Performance Requirements | 13 |
| 2.7 Supportability | 14 |
| 2.8 Design Constraints | 14 |
| 2.9 Interfaces | 15 |
| 2.9.1 User Interfaces | 15 |
| 2.9.2 Hardware Interfaces | 15 |
| 2.9.3 Software Interfaces | 15 |
| 3. HIGH LEVEL DESIGN | 16 |
| 3.1 System Architecture | 16 |
| 3.2 Core Modules | 16 |
| 3.3 Flow Chart | 18 |
| 4.IMPLEMENTATION | 19 |
| 4.1 Implementation Requirements | 19 |
| 4.2 Implementation Details | 19 |
| 4.3 Engine/Module Selection | 21 |
| 4.4 IDE Selection | 21 |
| 4.5 Language Selection | 21 |
| 4.6 Platform Selection | 21 |
| 4.7 Coding Guidelines | 22 |
| 4.8 Implementation procedure | 22 |
| 5 . RESULTS AND SCREENSHOTS | 23 |
| 6.CONCLUSION | 24 |
| 6.1 Conclusion | 24 |
| 6.2 Limitations | 25 |
| 6.3 Future Scope | 26 |
| REFERENCES | 27 |

---

# CHAPTER 1

## INTRODUCTION

### 1.1 Overview

The Introduction explains the growing problem of weak, reused, shared, and stolen passwords and the lack of a simple, trusted verification mechanism for a college web portal. To solve this, the chapter presents an iris-based secure authentication system that allows a registered user to log in by presenting an eye image. It highlights how the system saves reliance on passwords, protects a protected dashboard, and uses a beginner-friendly interface with Django and OpenCV. The introduction also outlines the project’s focus on fail-closed design, measured evaluation, and clear security limitations.

### 1.2 Introduction

Conventional password-based authentication can be affected by weak, reused, shared, or stolen passwords. This project explores iris-feature matching as an alternative verification mechanism for a controlled college-website prototype. The project must evaluate performance and security limitations rather than assume biometric authentication is infallible.

The system enrolls a user and persists a reproducible iris template in a database. A registered user opens the login page on a supported device, enters or selects an account identifier, and grants camera permission. The browser captures an image and sends it securely to the backend. The backend validates the upload, processes the image, and compares the template. On successful verification, Django creates an authenticated session; on failure, the user receives a generic retry or denial message.

The project is a Django website with session-based access control, local SQLite development, browser camera capture using JavaScript and explicit user permission, Python image processing with OpenCV and NumPy, template enrollment and verification for a claimed account, automated tests, and a performance evaluation report. It does not promise 100% accuracy, production deployment, liveness detection, or one-to-many national-scale identification.

### 1.3 Literature Survey

Not available

### 1.4 Problem Statement

Modern password-based login systems can be compromised by weak, reused, shared, or stolen credentials. In a college web portal, unauthorized access can expose student attendance, fees, timetables, assessments, and internal marks. A biometric factor can reduce reliance on passwords, but it also creates new requirements: consented enrollment, safe template storage, reliable image capture, measured error rates, and safe failure when data is poor.

The project therefore addresses the problem of building a complete, testable web workflow that enrolls a consented iris template for an approved account, captures an eye image through a browser, extracts and compares a reproducible feature template, grants a protected session only on verified success, denies all ambiguous or failed cases, and reports measured FAR, FRR, threshold choice, and limitations without claiming perfection.

### 1.6 Proposed System

The proposed system is a Django web application with a browser layer, request-validation layer, iris service layer, persistence layer, and access-control layer. The browser layer renders clear landing, login, registration, and dashboard pages and requests camera permission only after a user action. The request-validation layer enforces CSRF, rate limiting, upload size limits, header-based dimension checks, and post-decode validation. The iris service layer loads `iris_extract.py`, detects eyes, normalizes the iris, encodes the template, reconstructs saved templates, and performs comparisons.

The persistence layer stores a versioned `IrisTemplate` with code, mask, shape, dtype, encoding version, enrollment status, timestamps, and optional facial descriptors through the Django ORM. The access-control layer creates a session only after successful verification and checks authentication and role on every protected page. Student verification can be 1:1 when an identifier is supplied or an explicit 1:N identification mode; staff verification uses a staff-only population. Raw images are processed in memory and are not retained by default.

Expected outcomes are a new test user enrolled through the defined process, a saved template that loads without shape or dtype corruption, a genuine comparison that follows the expected decision path, an impostor comparison that does not receive access, protected routes that deny unauthenticated requests, and failures that fail closed.

---

# CHAPTER 2

## SOFTWARE REQUIREMENTS SPECIFICATION

### 2.1 Specific Requirements

The system needs an intuitive, beginner-friendly interface that enables a registered student or staff member to log in using an eye image. The backend uses Django to process user requests, validate uploads, compare biometric templates, manage sessions, and protect dashboards. The platform must provide relevant information about the authentication result, produce controlled enrollment and re-enrollment records, and keep all activity secure. Results, such as access granted or denied, should be shown quickly, and all sensitive actions must be logged without exposing templates.

#### 2.1.1 Product Functions

- Interactive, beginner-friendly login and registration pages usable on desktop and mobile browsers.
- Camera capture using `navigator.mediaDevices.getUserMedia` with explicit user permission and file-upload fallback.
- Validation tools for image size, type, readability, dimensions, and decompression-bomb protection.
- Versioned iris-template storage with code, mask, shape, dtype, and encoding version.
- 1:1 account verification and explicit 1:N student identification with calibrated thresholds.
- Protected student and staff dashboards with server-side role checks.
- Controlled enrollment, re-enrollment, and deletion of test accounts and templates.
- Repeatable evaluation output with FAR, FRR, threshold selection, and latency.
- Audit logging for sensitive actions without logging raw images or template bytes.

### 2.2 User Characteristics

Primary users are students and staff with basic familiarity using a smartphone or desktop web browser. The interface must be understandable to a beginner and an ordinary test user, as stated in the project objectives and NFR-01. Users are expected to grant camera permission when prompted and follow on-screen instructions for framing the eye. No prior technical knowledge of biometric systems is required.

### 2.3 General Constraints

A secure internet connection is necessary when accessing the platform; camera access generally requires HTTPS or localhost. Performance speed depends on image quality, capture resolution, and the detection path used. The application must comply with the project’s privacy principles: consented data only, minimization of raw-image retention, no template exposure through frontend responses, exclusion of datasets, captures, databases, and secrets from version control, and a documented deletion process. The project must clearly state that it is an academic demonstration and not production identity infrastructure.

### 2.4 Assumptions and Dependencies

The application is developed with Python, Django, NumPy, and OpenCV, with SQLite for local development. The supplied `iris_extract.py` is assumed to be usable after inspection and testing. Python version and dependency compatibility must be checked in the actual environment; `requirements.txt` pins compatible versions. Optional YuNet and SFace model files may be present in `models/`; if absent, the application falls back to Haar cascades and iris-only matching. Mobile camera quality may be insufficient for accurate iris extraction and must be tested early. Evaluation uses synthetic multi-session cohorts and is not evidence of real-world accuracy.

### 2.5 Functional Requirements

#### 2.5.1 User Module

- Provide a clear landing page and an iris-login page.
- Request camera permission after explicit user action; on denial or camera unavailability, show a useful retry message and do not grant access.
- Validate image size, type, readability, and basic dimensions before processing.
- Invoke the iris engine to extract a template from an accepted image; extraction failure fails closed.
- Associate a person’s approved iris sample/template with a unique account and prevent duplicate usernames.
- Store a template in a documented, versioned format including code, mask, shape, dtype, and encoding version.
- Identify the account intended for access and compare the captured template with that account’s enrolled template.
- Use a threshold selected on validation data, not a threshold taken only from a source-code comment.
- Create an authenticated Django session only after successful server-side verification.
- Deny mismatch, unknown account, missing template, poor capture, invalid mask, or processing error without revealing stored biometric information.
- Verify authentication server-side on protected routes.
- Support controlled enrollment, re-enrollment, and deletion of test accounts and templates.

#### 2.5.2 Admin Module

- Use Django Admin for authorized account and template administration.
- Restrict template-byte editing; admin forms exclude code and mask fields.
- Create superusers with `python manage.py createsuperuser` for `/admin/`.
- Support staff re-enrollment through `/staff/re-enroll/` with audit logging.
- Delete templates and user profiles through Django Admin.
- Run `python manage.py evaluate` to regenerate the evaluation report.
- Review attendance and fee information through staff portal pages.

### 2.6 Performance Requirements

The system should remain responsive during a normal login attempt. NFR-08 requires practical capture-to-decision latency to be recorded during evaluation rather than promising a fixed response time. The evaluation report records 464.61 ms mean extraction latency, 11.321 ms mean comparison latency, and approximately 475.93 ms end-to-end decision latency for the full synthetic cohort. A later quick smoke run recorded 91.79 ms extraction, 15.778 ms comparison, and approximately 107.57 ms end-to-end decision latency. Uploads are capped at 8 MB, with header caps of 20 megapixels and 8192 pixels per edge; images larger than 1600 px on the longest edge are downscaled before detection.

### 2.7 Supportability

- Maintainability: image processing, matching, persistence, and views are separated into modules with descriptive names and tests.
- Portability: setup instructions are provided for Windows PowerShell and standard Python tooling.
- Compatibility: desktop and mobile browsers are supported through HTML, CSS, and JavaScript.
- Testability: important components are testable independently of the live camera and browser through Django tests and pytest.
- Reliability: malformed inputs and failures fail closed without exposing stack traces or biometric data.

### 2.8 Design Constraints

- Access is decided only on the backend.
- Unknown account and failed matching must not create a session.
- Request size and type checks must occur before image decoding.
- CSRF protection must be enabled for state-changing requests.
- Secrets must be managed through environment configuration.
- Raw images, templates, and unnecessary matching details must not be logged.
- The matcher alone does not provide liveness or robust presentation-attack detection.
- Consented test data and appropriate authorization are required for biometric collection.
- The prototype must be treated as an academic demonstration, not production-ready identity infrastructure.

### 2.9 Interfaces

#### 2.9.1 User Interfaces

- Home, login, register, student dashboard, and staff dashboard pages.
- Camera preview, capture button, and file-upload fallback.
- Attendance, fee, timetable, assessment, and internal-mark views.
- Staff attendance editor and staff re-enrollment page.
- Generic progress, retry, success, and failure messages.

#### 2.9.2 Hardware Interfaces

- Server: a machine capable of running Python, Django, NumPy, and OpenCV.
- Client: any modern smartphone, tablet, laptop, or desktop computer with a browser.
- Input devices: touchscreen, mouse, keyboard, and camera.
- Camera access requires user permission and a secure context on mobile browsers.

#### 2.9.3 Software Interfaces

- Operating system: development instructions target Windows PowerShell; Linux and macOS are also supported.
- Backend: Django 5.2.18, Python 3.11+, SQLite.
- Computer vision: OpenCV 4.10.0.84 and NumPy 2.x.
- Frontend: HTML, CSS, JavaScript, `navigator.mediaDevices.getUserMedia`.
- Optional models: OpenCV Zoo YuNet and SFace ONNX files under `models/`.
- Testing: Django test runner and pytest.
- IDE: Visual Studio Code is recommended by the architecture notes.

---

# CHAPTER 3

## HIGH-LEVEL DESIGN

### 3.1 System Architecture

The browser requests login, captures or uploads an image, and posts it to Django. Django views validate the request, apply rate limits, and call the iris service. The iris service validates image quality, runs eye/iris preprocessing, encodes features, reconstructs stored templates, checks versions, and applies the matcher and calibrated threshold. The Django ORM stores account records, template bytes, shape, dtype, encoding version, enrollment timestamps, and minimal audit metadata in SQLite. Access is granted only after a verified backend match.

```text
Mobile/desktop browser
  ├── HTML/CSS pages
  └── JavaScript camera capture (getUserMedia)
             |
             | image upload over same-origin HTTPS in deployment
             v
Django views / request validation
  ├── enrollment workflow
  ├── verification workflow
  ├── session and authorization checks
  └── generic user-facing result
             |
             v
Iris service layer
  ├── image validation and quality checks
  ├── eye/iris preprocessing
  ├── feature encoding
  ├── template reconstruction/version checks
  └── matcher + calibrated threshold
             |
             v
Django ORM / SQLite (development)
  ├── account record
  ├── iris template bytes
  ├── array shape, dtype and encoding version
  ├── enrollment timestamps/status
  └── minimal audit metadata (no biometric content)
```

### 3.2 Core Modules

1. User Authentication & Profiles – student and staff accounts, sessions, and role checks.
2. Iris Enrollment – capture, validate, encode, and persist a versioned template.
3. Image Validation – size, type, dimension, readability, and quality checks.
4. Iris Encoding – eye detection, segmentation, normalization, CLAHE, and Gabor encoding.
5. Template Reconstruction – shape, dtype, version, and payload validation before matching.
6. Matcher – masked Hamming distance with shift tolerance and calibrated thresholds.
7. Face Assist – optional bounded SFace similarity rescue for 1:1 verification only.
8. Protected Portals – student and staff dashboards with server-side checks.
9. Evaluation – `manage.py evaluate` reports FAR, FRR, EER, threshold sweep, and latency.

### 3.3 Flow Chart

A flow chart represents the logical flow of operations within the system. It describes each step in the process from input acquisition to output visualization and reporting.

```text
Start
  |
  v
User opens login page and identifies account
  |
  v
Explicit action -> camera permission / file upload
  |
  v
Capture posted with CSRF token
  |
  v
Django validates size, type, dimensions, and rate limit
  |
  v
Iris service validates image and extracts template
  |
  +-- failure ----------> generic retry/denial; no session
  |
  v
Load enrolled template and compare with calibrated threshold
  |
  +-- mismatch/ambiguous -> generic retry/denial; no session
  |
  v
Create Django session only on successful verification
  |
  v
Protected dashboard checks session server-side
  |
  v
End
```

Fig. 3.3 Flow chart

---

# CHAPTER 4

## IMPLEMENTATION

The implementation phase of the Iris-Based Secure Authentication System transforms the system design into a working web application that supports iris enrollment, verification, protected dashboards, and quantitative evaluation. This stage focuses on converting all functional modules—camera capture, image validation, feature extraction, template persistence, matching, access control, and reporting—into an integrated and testable system. Each component is implemented to ensure clear failure paths, reliable session control, and maintainability for daily demonstration use.

The primary objective is to deploy a local web-based prototype that allows a registered student or staff member to log in with an eye image, access a role-specific dashboard, and deny all failed or ambiguous attempts. Implementation requires the coordination of Django views, Python image processing, SQLite persistence, JavaScript camera capture, and evaluation tooling to deliver a seamless verification experience.

### 4.1 Implementation Requirements

Software and Hardware:

- Frontend: HTML, CSS, and JavaScript with `navigator.mediaDevices.getUserMedia`.
- Backend: Django 5.2.18 with session, CSRF, ORM, and admin support.
- Database: SQLite for local development.
- Computer vision: OpenCV 4.10.0.84 and NumPy 2.x.
- Iris engine: `iris_extract.py` with eye detection, segmentation, normalization, enhancement, encoding, and matching helpers.
- Optional models: `models/face_detection_yunet_2023mar.onnx` and `models/face_recognition_sface_2021dec.onnx`.
- IDE: Visual Studio Code is recommended.
- Operating System: Windows 10/11 PowerShell setup is documented; the application is cross-platform.

Libraries & Tools:

- `iris_auth_app/services.py` for enrollment, extraction, matching, and verification services.
- `iris_auth_app/models.py` for `IrisUser` and `IrisTemplate`.
- `iris_auth_app/views.py` for request handling and authorization.
- `manage.py evaluate` for quantitative benchmarking.
- Django test runner and pytest for verification.

### 4.2 Implementation Details

The system is built using a modular architecture where each major feature operates as an independent but connected component. The workflow begins when a user registers or an administrator creates an account. During enrollment, the browser captures an eye image and posts it to the register endpoint. The view validates the upload, decodes it in memory, and calls the iris service to detect eyes and extract the primary and optional secondary eye template. The service also extracts optional facial/periocular descriptors and a 128-D SFace embedding when models are available. The template is serialized and saved through `IrisTemplate.create_for_user` with encoding version `gabor-eye-crop-v2`.

At login, the user supplies a username or student ID for 1:1 verification or uses the explicit identification path. The captured image is processed in the same way. The matcher compares the captured code and mask with every stored code and mask pair for the account, using the minimum distance. If the distance is at or below the calibrated threshold, or if a bounded SFace rescue succeeds for 1:1 login, the view creates a Django session and redirects to the correct dashboard. Otherwise the response is generic and no session is created.

Student and staff dashboards re-check authentication and role on the server. Attendance, fee, timetable, assessment, and internal-mark pages are protected by the same access-control boundary. Raw images are never written to disk during authentication; only the abstract template and metadata are persisted.

### 4.3 Engine/Module Selection

- Django for web routing, sessions, CSRF, ORM, and admin.
- Python for backend logic, image processing, and evaluation.
- OpenCV and NumPy for image decoding, cascade detection, YuNet/SFace support, segmentation helpers, and Gabor-related encoding.
- SQLite for local development.
- YuNet and SFace for improved face/eye localization and bounded 1:1 face assist.
- JavaScript `getUserMedia` for browser camera capture.
- Django test runner and pytest for automated verification.

These technologies were selected because they are available in the project environment, are compatible with the supplied extractor, and support the stated academic scope.

### 4.4 IDE Selection

Visual Studio Code is recommended by the architecture notes for development due to its Python and Django support, integrated terminal, debugging, and Git integration. Any editor that supports Python development can be used.

### 4.5 Language Selection

Python is used for the backend, image processing, matching, persistence services, and evaluation. JavaScript is used in the browser for camera capture, frame throttling, and AJAX submission. HTML and CSS define the interface structure and styling. The Django ORM provides database access without handwritten SQL in application code.

### 4.6 Platform Selection

The project is developed and tested on Windows 10/11 using PowerShell, as documented in the README and TRD NFR-06. The same Python tooling is portable to Linux and macOS. Browser clients may use Windows, macOS, Android, or iOS as long as a modern browser is available; camera access on mobile generally requires HTTPS or localhost.

### 4.7 Coding Guidelines

- Inspect existing repository files before changing code.
- Keep image processing in `iris_extract.py`, service orchestration in `services.py`, request handling in `views.py`, and routing in `urls.py`.
- Use descriptive function, class, and variable names.
- Preserve the existing iris pipeline unless tests demonstrate a reason to change it.
- Validate all input and fail closed on malformed data, poor quality, missing templates, or processing errors.
- Do not expose template bytes, raw images, distances, or stack traces to end users.
- Do not log raw images, templates, or unnecessary matching details.
- Keep secrets out of source control and use environment configuration.
- Add tests for important functions and security-sensitive flows.
- Do not claim 100% accuracy or liveness.

### 4.8 Implementation procedure

A. User Registration & Verification

Users register through `/register/` or staff registration endpoints. Profiles are stored in the database, and an approved eye sample is associated with the account. Duplicate usernames are prevented.

B. Iris Template Enrollment

Users upload or capture an eye image. The backend validates the image, extracts code and mask arrays, checks shape and mask usability, and saves a versioned template through the ORM.

C. Iris Login

Users open `/login/` or `/staff/login/`, identify an account where required, capture or upload an eye image, and receive access only after a successful server-side match.

D. Protected Dashboard

After verification, Django creates a session and redirects to `/dashboard/` or `/staff/dashboard/`. Protected pages re-check session and role server-side.

E. Evaluation

`python manage.py evaluate` generates a synthetic multi-session cohort, computes genuine and impostor distances, sweeps thresholds, measures latency, and writes `docs/EVALUATION_REPORT.md`.

---

# CHAPTER 5

## SCREENSHOTS

Not available

---

# CHAPTER 6

## CONCLUSION

### 6.1 Conclusion

The creation of the Iris-Based Secure Authentication System was executed through a systematic approach that included requirement gathering, module design, implementation, testing, and quantitative evaluation. The system is designed to help a college web portal verify a registered user through iris features while maintaining fail-closed behavior, server-side authorization, and privacy-aware template storage.

The workflow begins when a user registers or an administrator creates an account, after which an iris template is enrolled. The system then processes login captures, compares them with the enrolled template, and either creates a Django session or returns a generic denial. The overall architecture includes a frontend module built with HTML, CSS, and JavaScript; a web module built with Django; an iris engine built with OpenCV and NumPy; a persistence module using `IrisTemplate`; a matching and decision module with calibrated thresholds; and an evaluation module that reports FAR, FRR, EER, and latency.

Automated verification recorded 89 Django tests and 11 pytest tests in the clean baseline, along with deployment checks and Playwright login checks. The evaluation suite reports statistical separation between genuine and impostor comparisons using synthetic multi-session cohorts. These outcomes validate the implemented workflow as an academic demonstration, while the documentation explicitly avoids unsupported accuracy or liveness claims.

### 6.2 Limitations

- No Presentation Attack Detection (PAD) / Liveness: a photo or video replay can still match because the pipeline evaluates texture similarity only.
- Real-world FAR/FRR are unmeasured: the evaluation report uses synthetic iris textures, not consented real captures.
- 1:N student login remains enabled by default, which increases the false-accept surface compared with 1:1 verification.
- Face assist is a rescue, not a factor replacement; it must be tuned against real captures.
- Phone camera over LAN needs HTTPS for live camera access; file upload works over HTTP.
- Haar-only fallback localization can be fragile with glasses, head tilt, occlusion, and webcam perspective.
- Optional model files add approximately 37 MB to the repository.
- The in-memory rate limiter is suitable for a single-process demonstration only.
- The project is an educational prototype and is not intended for mission-critical enterprise identity management.

### 6.3 Future Scope

- Add presentation-attack detection, such as blink or head-movement checks, with separate evaluation.
- Collect consented, separate-split captures before making real-world accuracy claims.
- Require 1:1 identification for stricter deployments.
- Tune `IRIS_FACE_ASSIST_*` thresholds against real captures.
- Use HTTPS or a trusted tunnel for phone-camera testing.
- Keep large model files out of Git and document a download step if repository size matters.
- Move rate limiting to a shared store for multi-worker deployments.
- Add an enrollment-side image-quality gate for glare, blur, and occlusion.
- Continue documenting privacy, security, and institutional-review requirements before any real-student deployment.

---

## REFERENCES

Not available
