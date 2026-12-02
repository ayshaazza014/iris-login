<!-- Replace every bracketed placeholder below with the actual student, guide, and institutional details before submission. -->

# VISVESVARAYA TECHNOLOGICAL UNIVERSITY  
## BELAGAVI-590018  

## A MINI PROJECT REPORT ON  

## IRIS-BASED SECURE AUTHENTICATION SYSTEM FOR WEB APPLICATIONS  

Submitted in partial fulfilment of the requirements for the award of the degree of  

## BACHELOR OF ENGINEERING  
### IN  
## COMPUTER SCIENCE AND ENGINEERING  

Submitted By  

**[Student Name 1]** — **[USN 1]**  
**[Student Name 2]** — **[USN 2]**  
**[Student Name 3]** — **[USN 3]**  
**[Student Name 4]** — **[USN 4]**  

Under the Guidance of  

**[Guide Name]**  
Assistant Professor  
Department of Computer Science & Engineering  

**P.A. COLLEGE OF ENGINEERING**  
(Affiliated to Visvesvaraya Technological University & Recognized by AICTE)  
Near Mangalore University, MANGALORE – 574153, KARNATAKA  

**2025-26**

---

## CERTIFICATE

**P. A. COLLEGE OF ENGINEERING**  
(Affiliated to Visvesvaraya Technological University and Approved by AICTE)  
Near Mangalore University, Mangalore -574 153.  
Department of Computer Science and Engineering  

### CERTIFICATE

This is to certify that **[Student Name 1]**, USN **[USN 1]**, **[Student Name 2]**, USN **[USN 2]**, **[Student Name 3]**, USN **[USN 3]**, and **[Student Name 4]**, USN **[USN 4]**, have successfully completed the mini project entitled **“IRIS-BASED SECURE AUTHENTICATION SYSTEM FOR WEB APPLICATIONS”** as a partial fulfilment of the requirement of the 5th semester mini project (BCS586) in the Department of Computer Science & Engineering of the Visvesvaraya Technological University, Belagavi, during the year 2025-26.

Name & Signature of the Guide     Name & Signature of the Project Coordinator  

**[Guide Name]**            **[Coordinator Name]**  

Signature of HOD  
**Dr. Sharmila Kumari M**

### EXTERNAL VIVA

Name of the Examiners        Signature with date  

1. ______________________________  
2. ______________________________  

---

## DECLARATION

**P. A. COLLEGE OF ENGINEERING**  
(Affiliated to Visvesvaraya Technological University and Approved by AICTE)  
Near Mangalore University, Mangalore -574 153.  
Department of Computer Science and Engineering  

### DECLARATION

We, students of Fifth Semester, B.E., in the Department of Computer Science and Engineering, P.A. College of Engineering, Mangalore, declare that the project entitled **IRIS-BASED SECURE AUTHENTICATION SYSTEM FOR WEB APPLICATIONS** has been carried out by us and submitted in partial fulfilment of the course requirements for the award of the degree in Bachelor of Engineering in Computer Science and Engineering of Visvesvaraya Technological University, Belagavi, during the academic year 2025-26.

The matter embodied in this report has not been presented to any other University or Institution for the award of any Degree or Diploma.

**[Student Name 1]** — **[USN 1]**  
**[Student Name 2]** — **[USN 2]**  
**[Student Name 3]** — **[USN 3]**  
**[Student Name 4]** — **[USN 4]**  

Department of Computer Science and Engineering  
P.A. College of Engineering  
Mangalore -574153  

Date: ____________________  
Place: Mangalore  

---

## ABSTRACT

Password-based authentication is affected by weak, reused, shared, and stolen credentials. This mini project demonstrates a web login flow in which iris texture features act as the primary biometric verification step for a protected college-web application. A registered user opens the login page, identifies an account, captures an eye image through the browser camera or uploads a sample image, and the backend extracts a normalized iris code and compares it with the enrolled template. Access to the dashboard is granted only after a successful server-side verification; mismatch, poor image quality, missing template, unknown account, or processing error always fails closed.

The system is implemented with Django, Python, OpenCV, NumPy, SQLite, HTML, CSS, and JavaScript. The image-processing pipeline reuses and extends the supplied `iris_extract.py`: face/eye localization with YuNet and Haar cascades, pupil and limbus estimation, Daugman rubber-sheet normalization to a fixed 64×512 polar representation, CLAHE enhancement, 2D Log-Gabor binary encoding (`gabor-eye-crop-v2`), and masked multi-shift Hamming-distance comparison. The stored template is versioned and contains the code, mask, shape, dtype, encoding version, and optional facial/periocular descriptors. A bounded rate limiter, upload-size and dimension validation, CSRF protection, server-side authorization, and privacy-minimizing in-memory processing are included.

An automated evaluation suite measures genuine and impostor distance distributions and derives FAR, FRR, EER, zero-FAR thresholds, and latency. The project explicitly avoids claiming 100% accuracy: the reported benchmark uses synthetic multi-session cohorts, and real-world performance depends on camera quality, lighting, segmentation, and threshold choice. The demonstration also does not provide liveness or presentation-attack detection. Within these limits, the project shows a complete, testable, fail-closed biometric verification workflow suitable for an academic prototype.

---

## ACKNOWLEDGEMENT

The successful completion of any task would be incomplete without mentioning the people who made it possible. We express our sincere gratitude to everyone who guided and supported this mini project.

We would like to thank our mini project guide **[Guide Name]**, Department of Computer Science & Engineering, P.A. College of Engineering, Mangalore, for continuous guidance, technical advice, and encouragement throughout the design and implementation of this work.

We are grateful to our mini project coordinators **[Coordinator Name]** and **[Coordinator Name 2]**, Department of Computer Science & Engineering, P.A. College of Engineering, Mangalore, for their advice, inspiration, and support.

We thank our HOD, **Dr. M. Sharmila Kumari**, Department of Computer Science & Engineering, P.A. College of Engineering, Mangalore, for being a source of inspiration and for providing the facilities needed for this work.

We also thank **Dr. Ramis M. K.**, Principal, P.A. College of Engineering, Mangalore, for his support throughout the course of the project.

We are grateful to the Department of Computer Science & Engineering and to P.A. College of Engineering for imparting the knowledge that enabled us to complete this project. We also thank the teaching and non-teaching staff of the department for their help and support.

Finally, we acknowledge the developers of OpenCV, Django, NumPy, and the OpenCV Zoo model providers, whose open-source tools and MIT-licensed models made this prototype possible.

**[Student Name 1]**  **[USN 1]**  
**[Student Name 2]**  **[USN 2]**  
**[Student Name 3]**  **[USN 3]**  
**[Student Name 4]**  **[USN 4]**

---

## TABLE OF CONTENTS

| Contents | Page No. |
|---|---:|
| **1. INTRODUCTION** | **8** |
| 1.1 Overview | 8 |
| 1.2 Introduction | 8 |
| 1.3 Literature Survey | 8–13 |
| 1.4 Problem Statement | 14 |
| 1.5 Objectives | 15 |
| 1.6 Proposed System | 16 |
| 1.7 Performance Evaluation | 17 |
| **2. SOFTWARE REQUIREMENTS SPECIFICATION** | **18** |
| 2.1 Specific Requirements | 18 |
| 2.1.1 Product Functions | 18 |
| 2.2 User Characteristics | 18 |
| 2.3 General Constraints | 19 |
| 2.4 Assumptions and Dependencies | 19 |
| 2.5 Functional Requirements | 20 |
| 2.5.1 Student Module | 20 |
| 2.5.2 Staff / Admin Module | 20 |
| 2.6 Performance Requirements | 20 |
| 2.7 Supportability | 20 |
| 2.8 Design Constraints | 21 |
| 2.9 Interfaces | 22 |
| 2.9.1 User Interfaces | 22 |
| 2.9.2 Hardware Interfaces | 22 |
| 2.9.3 Software Interfaces | 22 |
| **3. HIGH LEVEL DESIGN** | **23** |
| 3.1 System Architecture | 23 |
| 3.2 Core Modules | 23 |
| 3.3 Flow Chart | 25 |
| **4. IMPLEMENTATION** | **26** |
| 4.1 Implementation Requirements | 26 |
| 4.2 Implementation Details | 26 |
| 4.3 Engine / Module Selection | 28 |
| 4.4 IDE Selection | 28 |
| 4.5 Language Selection | 28 |
| 4.6 Platform Selection | 28 |
| 4.7 Coding Guidelines | 29 |
| 4.8 Implementation Procedure | 29 |
| **5. RESULTS AND SCREENSHOTS** | **31–34** |
| 5.1 Functional Results | 31 |
| 5.2 Evaluation Results | 32 |
| 5.3 Verification Evidence | 32 |
| 5.4 Face-Assist Validation | 33 |
| 5.5 Screenshots | 34 |
| **6. CONCLUSION** | **35** |
| 6.1 Conclusion | 35 |
| 6.2 Limitations | 36 |
| 6.3 Future Scope | 37 |
| **REFERENCES** | **38** |

---

# CHAPTER 1  
## INTRODUCTION

### 1.1 Overview

This chapter introduces the need for biometric verification in a college web portal and explains how iris-feature matching can replace or strengthen conventional password login. The system enrolls a consented iris sample for an approved account, stores a versioned template, and later compares a live or uploaded capture against that template. Access decisions are made only on the server. The chapter also reviews prior work in iris recognition, states the problem, lists objectives, describes the proposed system, and summarizes the performance-evaluation approach.

### 1.2 Introduction

Conventional authentication depends on something the user knows, such as a password. Weak passwords, password reuse, sharing, and credential theft therefore remain common causes of unauthorized access. Biometric authentication uses something inherent to the person, such as a fingerprint, face, or iris. Among these, the iris offers rich texture, stability over time, and resistance to casual copying when captured under controlled conditions.

This project demonstrates a Django web application in which a user logs in by presenting an eye image instead of entering a password. The browser captures the image through `getUserMedia` after an explicit user action, or the user uploads a sample image. The image is validated, processed in memory by an OpenCV/NumPy pipeline, converted into a binary iris code, and compared with the enrolled template. A Django session is created only when the match succeeds.

The prototype is intended for academic demonstration. It does not claim 100% accuracy, does not provide liveness detection, and is not intended for production college identity management.

### 1.3 Literature Survey

A literature survey identifies the principles, strengths, and limitations of existing biometric research. The following ten works and resources guided the design of this project.

#### [1] Daugman (1993) — Statistical Independence and IrisCode

**Methodology:** Daugman proposed a mathematical model for iris recognition based on the phase information of iris texture. The iris region is normalized from an annular physical region into a rectangular polar representation, encoded using quadrature demodulation, and compared with another code using fractional Hamming distance.

**Results:** The work established that iris patterns contain enough independent phase information to support high-confidence personal recognition. It introduced the concept of a compact binary IrisCode and a statistical decision rule based on the improbability of two unrelated irises producing the same code.

**Limitations:** The reported confidence depends on good segmentation, adequate resolution, and controlled acquisition. The original work does not solve poor illumination, eyelid occlusion, eyeglass reflection, or presentation attacks; those remain implementation concerns.

#### [2] Daugman (2004) — How Iris Recognition Works

**Methodology:** This paper gives a complete practical formulation of iris recognition: image acquisition, limbus and pupil localization, rubber-sheet normalization, enhancement, demodulation with 2D Gabor-like filters, and Hamming-distance matching with shift tolerance.

**Results:** It shows how a normalized iris can be represented as a binary code plus a validity mask so that unreliable pixels are excluded from comparison. The mask and shift-tolerant matcher became a standard pattern for later implementations.

**Limitations:** Performance is strongly affected by segmentation accuracy. A wrong pupil or limbus boundary corrupts the normalized texture. The method also assumes cooperation and a reasonably clear eye image.

#### [3] Wildes (1997) — Image Registration Approach

**Methodology:** Wildes treated iris recognition as a pattern-registration problem. Images are segmented, normalized, and aligned using image-registration techniques before comparison.

**Results:** The study demonstrated that iris texture can be compared after geometric normalization and alignment, supporting the feasibility of iris identity verification outside a purely theoretical model.

**Limitations:** Registration-based methods can be computationally heavier than binary-code comparison and are sensitive to large pupil dilation changes, motion blur, and non-uniform illumination.

#### [4] Boles and Boashash (1998) — Wavelet Zero-Crossings

**Methodology:** The authors represented one-dimensional signals obtained from concentric iris rings using wavelet transforms and compared zero-crossing representations.

**Results:** The work showed that wavelet-based texture descriptors can capture discriminative iris information and that multi-resolution analysis is useful for biometric representation.

**Limitations:** One-dimensional ring signals discard some two-dimensional texture context. The approach requires careful sampling and is less robust when segmentation is inaccurate.

#### [5] Ma, Tan, Wang, and Zhang (2002) — Multichannel Gabor Filtering

**Methodology:** This work applied multichannel Gabor filters to normalized iris images, exploiting Gabor filters' ability to encode local frequency and orientation information.

**Results:** Gabor filtering proved effective for extracting iris texture features and influenced many later iris encoders, including the classic binary-code approach used in this project.

**Limitations:** Filter parameters must be chosen for the expected image scale and resolution. A filter bank tuned for one camera or normalized size may transfer poorly to another unless normalization is consistent.

#### [6] Jain, Pankanti, and Prabhakar (2003) — Biometric Security and Privacy

**Methodology:** This paper examines biometric systems from a security and privacy perspective, including template protection, error rates, spoofing, and the difference between authentication and identification.

**Results:** It emphasizes that biometrics are not secrets in the same way passwords are, that templates must be protected, and that system-level security controls are required around the matcher.

**Limitations:** It does not provide a specific web implementation. The guidance must be translated into application controls such as rate limiting, CSRF protection, upload validation, template non-disclosure, and consent.

#### [7] OpenCV Zoo (YuNet and SFace) — Face and Face-Embedding Models

**Methodology:** OpenCV Zoo distributes YuNet, a lightweight face detector with five facial landmarks, and SFace, a compact face-recognition model that produces a 128-dimensional embedding. Both models are available under the MIT license and can be loaded through OpenCV's DNN module.

**Results:** In this project, YuNet landmarks provide eye regions that are more tolerant of glasses, head tilt, and webcam perspective than Haar cascades alone. SFace embeddings provide an optional second-factor rescue for marginal 1:1 iris matches.

**Limitations:** These models assist localization and provide supporting evidence; they do not prove liveness. Performance depends on face visibility, model availability, and threshold calibration. They must not replace the iris decision in the 1:N path.

#### [8] Django Software Foundation (2026) — Web Framework Security Documentation

**Methodology:** Django's documentation specifies built-in protections for sessions, CSRF, password hashing, file uploads, and deployment settings.

**Results:** The project uses Django sessions, CSRF middleware, server-side view checks, and ORM-backed template persistence. Django's request lifecycle provides a clear place to validate uploads before decoding images.

**Limitations:** Framework defaults do not automatically enforce biometric-specific controls such as fail-closed matching, image-quality checks, rate limiting for biometric attempts, or non-disclosure of template bytes. These were implemented separately.

#### [9] OWASP Foundation (2025) — Authentication and Input-Validation Guidance

**Methodology:** OWASP authentication and input-validation guidance recommends strong session handling, generic failure messages, rate limiting, server-side authorization, safe file handling, and protection against common web vulnerabilities.

**Results:** The prototype applies these ideas through generic denial messages, server-side access control, bounded rate limiting, upload size and dimension checks, CSRF protection, and no exposure of biometric data in responses.

**Limitations:** The in-memory rate limiter is suitable for a single-process demonstration only. A real deployment would need a shared store and trusted-proxy handling; liveness and presentation-attack detection also remain outside OWASP web guidance.

#### [10] ISO/IEC 19795-1:2021 — Biometric Performance Testing

**Methodology:** ISO/IEC 19795-1 defines principles for biometric performance testing and reporting, including separate enrollment, validation, and test data and the reporting of false-accept and false-reject rates.

**Results:** The project's `manage.py evaluate` command follows the same spirit: it generates multi-session subject cohorts, computes genuine and impostor comparisons, sweeps thresholds, and reports FAR, FRR, EER, and latency.

**Limitations:** The current evaluation uses synthetic iris textures rather than consented real captures. The numbers are therefore useful for pipeline calibration and regression testing, not as evidence of real-world accuracy.

### 1.4 Problem Statement

Password-only login systems remain vulnerable to weak, reused, shared, and stolen credentials. In a college web portal, unauthorized access can expose academic records, attendance, fee information, and internal marks. A biometric factor can reduce reliance on passwords, but it introduces new requirements: consented enrollment, safe template storage, reliable image capture, measured error rates, and fail-closed behavior when data is poor.

The problem addressed by this project is therefore not simply “use an iris image instead of a password.” It is to build a complete, testable web workflow that:

1. enrolls an iris template for an approved account,
2. captures or uploads an eye image through a browser,
3. extracts and compares a reproducible feature template,
4. grants a protected session only on verified success,
5. denies all ambiguous or failed cases, and
6. reports measured FAR, FRR, threshold choice, and limitations without claiming perfection.

### 1.5 Objectives

- Reuse and inspect the supplied `iris_extract.py` pipeline where suitable.
- Build a Django website with student and staff login portals.
- Capture an eye image in the browser with explicit camera permission and also support file upload.
- Validate upload size, type, readability, and dimensions before decoding.
- Extract a versioned iris template containing code, mask, shape, dtype, and encoding version.
- Store templates through the Django ORM without exposing them to the frontend.
- Compare a captured template with the claimed account's enrolled template.
- Create an authenticated Django session only after successful server-side verification.
- Fail closed for mismatch, unknown account, missing template, poor quality, or processing error.
- Provide protected student and staff dashboards with server-side checks.
- Provide repeatable evaluation, threshold calibration, FAR, FRR, and latency reporting.
- Document setup, usage, privacy, deletion, and limitations.

### 1.6 Proposed System

The proposed system is a Django web application with five cooperating layers:

1. **Browser layer:** HTML pages and JavaScript request camera permission after a user action, capture a frame, and post it to Django with a CSRF token.
2. **Request-validation layer:** Django views enforce CSRF, rate limiting, upload size limits, header-based dimension checks, and post-decode re-validation before image processing.
3. **Iris service layer:** `services.py` loads `iris_extract.py`, detects eyes, normalizes the iris, encodes the template, reconstructs saved templates, and performs comparisons.
4. **Persistence layer:** `IrisTemplate` stores binary template data and metadata in SQLite, linked one-to-one with an `IrisUser`.
5. **Access-control layer:** Dashboards and portal pages check authentication and role server-side. A session is never created on a failed or ambiguous match.

The student portal supports 1:1 verification when a username or student ID is supplied and an explicit 1:N identification mode when no identifier is given. The staff portal uses a separate staff-only population. Optional YuNet/SFace models improve eye localization and provide a bounded face-assist rescue for marginal 1:1 iris matches; the 1:N path remains iris-only.

Enrollment is performed through `/register/` for students and a staff registration/re-enrollment flow for staff. Administrators can review accounts and delete templates through Django Admin. Raw images are processed in memory and not retained by default.

### 1.7 Performance Evaluation

The project includes a repeatable evaluation command:

```powershell
python manage.py evaluate
```

The command creates a multi-subject, multi-session synthetic cohort, computes genuine and impostor comparisons, sweeps thresholds from 0.10 to 0.50, and writes a report to `docs/EVALUATION_REPORT.md`. It reports:

- genuine and impostor distance means and standard deviations,
- Equal Error Rate (EER),
- zero-FAR operating threshold,
- FAR and FRR at the operational 1:N and 1:1 thresholds,
- extraction, comparison, and end-to-end decision latency.

This evaluation supports threshold calibration and regression testing. It does not replace testing on consented real-user captures, which would be required before any real deployment.

---

# CHAPTER 2  
## SOFTWARE REQUIREMENTS SPECIFICATION

### 2.1 Specific Requirements

The system shall provide a clear landing page, student login and registration pages, staff login and registration pages, protected dashboards, attendance/fee/timetable/assessment views, and a controlled re-enrollment workflow. It shall accept an eye image from a camera or file upload, validate it, process it into a biometric template, and compare that template with the claimed account's enrolled template. All access decisions shall be made on the server. Results shown to the user shall be generic and shall not reveal template bytes, distances, or implementation internals.

#### 2.1.1 Product Functions

- Responsive landing, login, registration, and dashboard pages.
- Browser camera capture with explicit user permission and file-upload fallback.
- Image size, type, dimension, and readability validation before processing.
- Iris template extraction with a documented, versioned format.
- 1:1 verification by username or student ID, and explicit 1:N student identification.
- Staff-only verification and staff dashboards.
- Server-side session creation only after a successful match.
- Controlled enrollment, re-enrollment, and deletion of templates.
- Rate limiting, CSRF protection, and generic failure messages.
- Automated evaluation of FAR, FRR, threshold, and latency.
- Audit logging for sensitive administrative actions without logging template content.

### 2.2 User Characteristics

The primary users are students and staff members with basic familiarity using a smartphone or desktop web browser. Users are expected to grant camera permission when prompted and to follow simple on-screen instructions for framing the eye. No knowledge of biometrics or image processing is required.

Typical users include:

- students accessing attendance, fees, timetable, assessments, and internal marks;
- staff members managing attendance and fee information;
- administrators creating accounts and removing test data;
- evaluators running the automated benchmark.

Error messages are written in plain language, for example: “No eye was detected. Move closer, face the camera, and try again.”

### 2.3 General Constraints

The prototype is designed for local development on Windows PowerShell using SQLite. Browser camera access requires a secure context: `localhost` is treated as secure, while phone access over LAN generally requires HTTPS or a trusted tunnel. The system must not claim 100% accuracy or liveness. It must use consented test data, exclude biometric files and populated databases from version control, and fail closed on any malformed or ambiguous input.

### 2.4 Assumptions and Dependencies

- Python 3.11+ is available and the supplied `.venv` is activated.
- Dependencies in `requirements.txt` are installed: Django 5.2.18, NumPy 2.x, OpenCV 4.10.0.84, and pytest 9.1.1.
- `DJANGO_SECRET_KEY` is supplied through `.env` or the environment.
- For phone-camera testing, HTTPS or a trusted development tunnel is available.
- Optional YuNet and SFace model files are present in `models/`; if absent, the application falls back to Haar cascades and iris-only matching.
- Evaluation synthetic cohorts are used only for calibration and regression, not for real accuracy claims.

### 2.5 Functional Requirements

#### 2.5.1 Student Module

- View the home page and student login page.
- Register an account and enroll an iris template.
- Log in with a username/student ID plus iris, or use the explicit identification mode.
- Capture an eye image through the browser or upload a PNG/JPEG file.
- Access the protected dashboard after successful verification.
- View attendance, fees, timetable, assessments, and internal marks.
- Receive generic retry or denial messages on failed verification.
- Log out to end the session.

#### 2.5.2 Staff / Admin Module

- Register and enroll staff accounts through the staff portal.
- Log in through the staff-only iris verification path.
- View the staff dashboard and attendance/fee views.
- Edit student attendance through the staff attendance editor.
- Re-enroll a staff or student template through the controlled re-enrollment page.
- Use Django Admin to create superusers, review accounts, and delete templates.
- Run `python manage.py evaluate` to regenerate the evaluation report.

### 2.6 Performance Requirements

The system should remain responsive during a normal login attempt. The evaluation suite records extraction latency, comparison latency, and end-to-end decision latency rather than promising a fixed value. The full-cohort evaluation report records approximately 465 ms extraction and 11 ms comparison per operation on the development machine; a later quick smoke run measured approximately 92 ms extraction and 16 ms comparison. Actual values depend on hardware, image size, and detector path.

Uploads are capped at 8 MB, with header-level caps of 20 megapixels and 8192 pixels per edge. Images larger than 1600 pixels on the longest edge are downscaled before eye detection so ordinary phone photos can be processed.

### 2.7 Supportability

- **Maintainability:** Image processing, matching, persistence, views, and templates are separated into modules.
- **Portability:** The application runs on Windows, Linux, or macOS with Python and OpenCV; clients use any modern browser.
- **Compatibility:** Student and staff portals are responsive on desktop and mobile browsers.
- **Testability:** Django tests and pytest unit tests exercise matching, template reconstruction, route protection, and enrollment without requiring a live camera.
- **Scalability:** The current SQLite database and in-memory rate limiter are suitable for a single-machine demonstration. A production deployment would require a stronger database and shared rate-limit store.

### 2.8 Design Constraints

- Access must be decided only by the server.
- No raw image or template may be returned in AJAX responses.
- Iris templates must be stored with shape, dtype, encoding version, and status metadata.
- Every failure path must fail closed.
- User-facing messages must not reveal account existence, stored biometric data, or internal distances.
- Camera access must follow an explicit user gesture and browser permission.
- The system must not claim liveness or presentation-attack resistance.
- Biometric files, populated databases, and secrets must be excluded from source control.

### 2.9 Interfaces

#### 2.9.1 User Interfaces

- Home page with project purpose and limitations.
- Student login and registration pages with camera preview, capture button, and file-upload fallback.
- Staff login and registration pages with role-specific redirects.
- Student dashboard with attendance, fee, timetable, assessment, and internal-mark links.
- Staff dashboard with attendance and fee management links.
- Staff re-enrollment page.
- Generic success, retry, and denial messages.

#### 2.9.2 Hardware Interfaces

- Server: any machine capable of running Python, Django, NumPy, and OpenCV.
- Client: smartphone, tablet, laptop, or desktop with a modern browser.
- Camera: front-facing or external webcam, used only after browser permission.
- Input: touchscreen, mouse, and keyboard.

#### 2.9.3 Software Interfaces

- Operating System: Windows 10/11 for development; Linux/macOS also supported.
- Backend: Django 5.2.18, Python 3.11+, SQLite.
- Computer vision: OpenCV 4.10.0.84 and NumPy 2.x.
- Frontend: HTML, CSS, JavaScript, `navigator.mediaDevices.getUserMedia`.
- Models: OpenCV Zoo YuNet and SFace ONNX files (MIT license).
- Testing: Django test runner and pytest.
- IDE: Visual Studio Code is recommended, but any Python IDE is usable.

---

# CHAPTER 3  
## HIGH-LEVEL DESIGN

### 3.1 System Architecture

The architecture follows a layered browser–server–engine–database design.

```mermaid
flowchart TD
    A[Mobile / desktop browser] -->|getUserMedia or file upload| B[Django views and request validation]
    B --> C[Iris service layer]
    C --> D[iris_extract.py: detect, normalize, enhance, encode]
    C --> E[Matcher: masked Hamming + optional fusion / face assist]
    B --> F[Django ORM / SQLite]
    F --> G[IrisUser and IrisTemplate]
    B --> H[Session and role checks]
    H --> I[Student or staff dashboard]
```

In the DOCX version, the same architecture is represented as a text diagram:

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
  ├── rate limit + CSRF + upload checks
  └── generic user-facing result
             |
             v
Iris service layer
  ├── image and quality validation
  ├── eye/iris preprocessing
  ├── feature encoding
  ├── template reconstruction/version checks
  └── matcher + calibrated threshold
             |
             v
Django ORM / SQLite
  ├── account record
  ├── iris template bytes
  ├── shape, dtype, encoding version
  ├── enrollment status/timestamp
  └── optional facial descriptors (no raw images)
```

### 3.2 Core Modules

1. **Account and enrollment module:** Creates `IrisUser` records and stores one active `IrisTemplate` per user. Supports controlled re-enrollment and deletion.
2. **Capture module:** Requests camera permission after a user action, captures a frame, and posts it with CSRF protection. File upload is supported for testing and accessibility.
3. **Validation module:** Checks file size, headers, dimensions, readability, and basic image structure before decoding and processing.
4. **Extraction module:** Detects face/eye regions, estimates pupil and iris boundaries, normalizes the annular iris into a 64×512 polar image, enhances texture with CLAHE, and encodes it into a binary code and mask.
5. **Template persistence module:** Serializes arrays into bytes with shape and dtype metadata, validates them on reconstruction, and rejects corrupted or unsupported templates.
6. **Matching module:** Computes masked Hamming distance with shift tolerance, optionally fuses periocular/facial descriptors, and applies a calibrated threshold.
7. **Face-assist module:** Uses SFace cosine similarity as a bounded rescue for marginal 1:1 iris matches only.
8. **Access-control module:** Creates Django sessions only after verified matches and checks authentication/role on every protected page.
9. **Evaluation module:** Generates synthetic multi-session cohorts, measures FAR/FRR/EER, and writes `docs/EVALUATION_REPORT.md`.

### 3.3 Flow Chart

```mermaid
flowchart TD
    S[Start: user opens login] --> I[Enter identifier / choose capture]
    I --> P[Browser requests camera permission]
    P -->|Denied| E[Show retry message; no session]
    P -->|Allowed| C[Capture frame and post with CSRF]
    C --> V{Django validation OK?}
    V -->|No| E
    V -->|Yes| X{Iris extraction OK?}
    X -->|No| E
    X -->|Yes| M{Enrolled template exists and valid?}
    M -->|No| E
    M -->|Yes| D{Distance <= threshold or bounded face rescue?}
    D -->|No| E
    D -->|Yes| L[Create Django session]
    L --> R[Redirect to protected dashboard]
    R --> Z[End]
```

Text representation for the DOCX version:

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
Django validates size, type, dimensions, rate limit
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

---

# CHAPTER 4  
## IMPLEMENTATION

The implementation phase converts the design into a working Django application that supports enrollment, iris verification, protected student and staff portals, and quantitative evaluation. Each component is implemented as a separable module so that image processing, matching, persistence, and web routing can be tested independently.

### 4.1 Implementation Requirements

**Software and hardware:**

- Python 3.11+ and a virtual environment (`.venv`).
- Django 5.2.18 for web routing, ORM, sessions, CSRF, and admin.
- NumPy 2.x for array operations.
- OpenCV 4.10.0.84 for image decoding, Haar cascades, YuNet, SFace, segmentation helpers, and Gabor-related processing.
- SQLite for local development.
- HTML, CSS, and JavaScript for the browser interface.
- Optional ONNX model files in `models/`.
- Windows 10/11 development machine; Linux and macOS are also supported.

**Libraries and tools:**

- `iris_extract.py` for detection, normalization, enhancement, encoding, and distance functions.
- `iris_auth_app/services.py` for the service-layer API.
- `iris_auth_app/models.py` for `IrisUser` and `IrisTemplate`.
- `iris_auth_app/views.py` for request handling.
- `manage.py evaluate` for benchmarking.
- pytest and Django's test runner for verification.

### 4.2 Implementation Details

The workflow begins when an authorized user registers or an administrator creates an account. During enrollment, the browser captures an eye image and posts it to the register endpoint. The view validates the upload, decodes it in memory, and calls the iris service to detect eyes and extract the primary and optional secondary eye template. The service also extracts optional facial/periocular descriptors and a 128-D SFace embedding when the models are available. The template is serialized and saved through `IrisTemplate.create_for_user` with encoding version `gabor-eye-crop-v2`.

At login, the user supplies a username/student ID for 1:1 verification or uses the explicit identification path. The captured image is processed in the same way. The matcher compares the captured code/mask pair with every stored code/mask pair for the account, using the minimum distance. If the distance is at or below the calibrated threshold, or if a bounded SFace rescue succeeds for 1:1 login, the view creates a Django session and redirects to the correct dashboard. Otherwise the response is generic and no session is created.

Student and staff dashboards re-check authentication and role on the server. Attendance, fee, timetable, assessment, and internal-mark pages are protected by the same access-control boundary. Raw images are never written to disk during authentication; only the abstract template and metadata are persisted.

### 4.3 Engine / Module Selection

- **Django** was selected for its mature session, CSRF, ORM, and admin features.
- **OpenCV and NumPy** were selected because the supplied extractor uses them and because they provide the required image operations without adding a deep-learning framework.
- **SQLite** was selected for a zero-configuration local database.
- **YuNet and SFace** were selected as optional MIT-licensed OpenCV Zoo models to improve eye localization and provide bounded 1:1 face assist.
- **pytest** was added for framework-independent unit tests of the iris template format.
- **JavaScript `getUserMedia`** was selected for browser camera capture because it works on mobile and desktop with explicit user permission.

### 4.4 IDE Selection

Visual Studio Code is recommended for development because it provides Python debugging, integrated terminal, Git integration, and extensions for Django and JavaScript. Any Python-compatible editor can be used.

### 4.5 Language Selection

Python is used for the backend, image processing, and evaluation. JavaScript is used in the browser for camera capture, frame throttling, and AJAX submission. HTML and CSS define the interface. SQL is used indirectly through the Django ORM.

### 4.6 Platform Selection

The project is developed and tested on Windows 10/11 with PowerShell. It can also run on Linux and macOS because its dependencies are cross-platform. Browser clients may use Windows, macOS, Android, or iOS as long as they provide a modern browser and, for camera access, a secure context.

### 4.7 Coding Guidelines

- Use descriptive names for functions, classes, and variables.
- Keep image processing in `iris_extract.py` and service orchestration in `services.py`.
- Keep web request handling in `views.py` and URL routing in `urls.py`.
- Define template schemas in `models.py`; never expose template bytes in responses.
- Handle invalid input by raising `ValidationError` or returning a generic denial.
- Do not log raw images, template bytes, or unnecessary match details.
- Write tests for each security-sensitive path.
- Document thresholds, model versions, and evaluation limitations.
- Keep secrets in `.env` and exclude it from Git.

### 4.8 Implementation Procedure

**A. User Registration and Enrollment**

1. User opens `/register/` or staff opens `/staff/register/`.
2. The browser requests camera permission only after a capture button is pressed.
3. The image is posted with a CSRF token.
4. Django validates size, type, dimensions, and rate limit.
5. The iris service detects an eye, normalizes the iris, and extracts code/mask arrays.
6. Optional secondary eye, facial descriptor, and SFace embedding are extracted.
7. `IrisTemplate.create_for_user` serializes the template and metadata.
8. The user receives a success or generic retry message.

**B. Iris Login**

1. User opens `/login/` or `/staff/login/`.
2. The user enters an identifier for 1:1 login or chooses the identification path.
3. A capture is taken or a file is uploaded.
4. The backend repeats validation and extraction.
5. The matcher compares against the enrolled template(s).
6. A successful match creates a Django session; all failures deny access.

**C. Student Portal**

The student dashboard links to attendance, fee, timetable, assessment, and internal-mark pages. Each page checks the server-side session before rendering data.

**D. Staff Portal**

The staff dashboard is restricted to `is_staff` users. Staff can review and update attendance, view fees, and re-enroll templates through controlled views.

**E. Evaluation**

Running `python manage.py evaluate` generates a synthetic cohort, computes genuine and impostor distances, calibrates thresholds, measures latency, and writes `docs/EVALUATION_REPORT.md`.

---

# CHAPTER 5  
## RESULTS AND SCREENSHOTS

### 5.1 Functional Results

The implemented system satisfies the main functional flows:

- a test account can be registered with an iris template;
- the saved template can be reconstructed with the recorded shape and dtype;
- a genuine capture can be compared with the enrolled template;
- a mismatching or invalid capture is denied;
- unknown users cannot access protected routes;
- failed processing never creates a session;
- staff and student portals are separated server-side;
- re-enrollment and deletion workflows are available.

### 5.2 Evaluation Results

The automated evaluation report in `docs/EVALUATION_REPORT.md` records the following key measurements for the full synthetic cohort:

| Metric | Iris-Only | Fused Multimodal |
|---|---:|---:|
| Subjects evaluated | 12 | 12 |
| Enrolled templates | 48 | 48 |
| Genuine comparisons | 72 | 72 |
| Impostor comparisons | 1056 | 1056 |
| Genuine distance (mean ± std) | 0.1039 ± 0.0449 | 0.1171 ± 0.0360 |
| Impostor distance (mean ± std) | 0.4581 ± 0.0329 | 0.4561 ± 0.0271 |
| Zero-FAR threshold | 0.32 | 0.35 |
| EER | 0.00% | 0.00% |
| FAR at operational threshold | 0.38% (1:1) | 0.00% |
| FRR at operational threshold | 0.00% | 0.00% |

A later quick smoke run recorded 91.79 ms average extraction, 15.778 ms average comparison, and approximately 107.57 ms end-to-end decision latency. These numbers are specific to the development hardware and synthetic cohort.

### 5.3 Verification Evidence

| Command | Recorded clean-baseline outcome |
|---|---|
| `python manage.py check` | 0 issues |
| `python manage.py test` | 89 tests, OK |
| `pytest tests` | 11 passed |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `python manage.py migrate --check` | No pending migrations |
| `python manage.py check --deploy` with production settings | 0 issues |
| Playwright file-upload login | Redirected to student dashboard |
| Playwright large 3000×2000 photo login | Redirected to student dashboard |
| Playwright staff file-upload login | Redirected to staff dashboard |

**Current working-copy note:** the workspace contains uncommitted UI-template edits. On the day this report was generated, `manage.py test` discovered 89 tests but 5 template/attendance-view assertions failed against those in-progress edits, while `pytest tests` still passed 11/11. The clean-baseline results above were recorded before those edits and should be re-run after the UI work is finalized.

### 5.4 Face-Assist Validation

A temporary enrollment from a face photo was verified against transformed captures of the same face. The transaction was rolled back afterward.

| Capture | Iris distance | SFace similarity | Decision |
|---|---:|---:|---|
| Same image | 0.0000 | 1.000 | Accepted by iris |
| Darker exposure | 0.1541 | 0.990 | Accepted by iris |
| Slight blur | 0.1972 | 0.976 | Accepted by iris |
| Added sensor noise | 0.4067 | 0.966 | Accepted via bounded face rescue |
| Strong brightness shift | 0.4851 | 0.992 | Rejected because iris distance exceeded 0.46 |
| Different person/photo | 0.4905 | 0.328 | Rejected |

This confirms that face assist can help a marginal genuine capture without accepting a different face. It remains a rescue, not a replacement for the iris factor.

### 5.5 Screenshots

> Insert final application screenshots in this section before submission. The pages below correspond to the implemented routes.

| Figure | Caption | Placeholder |
|---|---|---|
| Fig. 5.1 | Landing page showing project purpose and limitations | `[Insert home page screenshot]` |
| Fig. 5.2 | Student login page with camera and file-upload controls | `[Insert /login/ screenshot]` |
| Fig. 5.3 | Registration page with iris enrollment | `[Insert /register/ screenshot]` |
| Fig. 5.4 | Student dashboard after successful verification | `[Insert /dashboard/ screenshot]` |
| Fig. 5.5 | Staff login page | `[Insert /staff/login/ screenshot]` |
| Fig. 5.6 | Staff attendance editor | `[Insert /staff/attendance/ screenshot]` |
| Fig. 5.7 | Generated evaluation report excerpt | `[Insert docs/EVALUATION_REPORT.md screenshot]` |

---

# CHAPTER 6  
## CONCLUSION

### 6.1 Conclusion

The Iris-Based Secure Authentication System was developed through requirement gathering, module design, implementation, testing, and quantitative evaluation. The system demonstrates a complete biometric login workflow for a college web application: consented enrollment, template persistence, camera or file capture, image validation, feature extraction, template comparison, server-side session creation, and protected student/staff dashboards.

The major components work together as follows:

- **Frontend module:** HTML, CSS, and JavaScript provide responsive pages, explicit camera permission, capture controls, and generic feedback.
- **Web/request module:** Django handles routing, CSRF, sessions, uploads, authorization, and rate limiting.
- **Iris engine module:** OpenCV and NumPy detect eye regions, normalize iris texture, encode a versioned template, and compute masked Hamming distances.
- **Persistence module:** `IrisTemplate` stores code, mask, shape, dtype, encoding version, status, and optional descriptors without retaining raw images.
- **Matching and decision module:** Calibrated thresholds and bounded face assist produce fail-closed access decisions.
- **Evaluation module:** `manage.py evaluate` reports genuine/impostor distributions, FAR, FRR, EER, and latency.

The prototype shows that iris verification can be integrated into a web application without exposing biometric data to the browser. It also shows that a matching pipeline alone is not enough: validation, template metadata, fail-closed design, generic messages, and measured thresholds are essential parts of the system.

### 6.2 Limitations

- **No liveness or presentation-attack detection:** A high-quality photo or video replay could be presented to the camera. Blink/head-movement checks and screen-replay heuristics were reviewed but not integrated.
- **Synthetic evaluation data:** Reported FAR, FRR, EER, and latency are based on generated iris textures and simulated session noise. They are suitable for calibration and regression, not as real-world accuracy evidence.
- **Camera and lighting sensitivity:** Glasses reflection, direct sunlight, heavy shadows, low resolution, motion blur, and eyelid occlusion can degrade segmentation and increase false rejections.
- **1:N identification surface:** When no identifier is supplied, the student path compares against multiple enrolled templates, which increases the false-accept surface. A stricter deployment should require 1:1 identification.
- **Face assist is bounded but not a liveness factor:** It only helps marginal 1:1 iris cases within a fixed distance bound and similarity threshold; it must be recalibrated on real captures.
- **Single-process rate limiting:** The in-memory sliding-window limiter is adequate for a demo but does not share state across multiple workers or processes.
- **Phone camera over LAN:** Camera access generally requires HTTPS or a trusted tunnel; plain HTTP file upload is easier but does not enable live camera capture on most mobile browsers.
- **Enrollment authorization:** The student self-registration flow is convenient for a demo. A real deployment would need an approved operator to verify identity and consent before enrollment.
- **Model size:** The SFace ONNX file adds roughly 37 MB to the repository. It is MIT-licensed but should be downloaded separately if repository size matters.
- **Academic scope:** The system is not production identity infrastructure and requires privacy, security, and institutional review before any real-student deployment.

### 6.3 Future Scope

Future enhancements can improve robustness and security:

1. **Presentation-attack detection:** Add multi-frame blink and head-movement checks, specular-reflection analysis, or a trained PAD model; evaluate it separately.
2. **Real consented dataset:** Collect separate enrollment, validation, and test captures from many volunteers with informed consent, then recalibrate all thresholds.
3. **Shared rate-limit store:** Move rate limiting to Redis or a database table so multiple workers enforce one policy.
4. **Trusted-proxy handling:** Use `REMOTE_ADDR` by default and honor forwarded headers only behind a trusted reverse proxy with explicit configuration.
5. **Stronger enrollment workflow:** Require staff or administrator approval before a template becomes active.
6. **Image-quality gate at enrollment:** Reject blurry, overexposed, or heavily occluded samples before they become active templates.
7. **Template protection:** Investigate encryption at rest, key management, and biometric template protection schemes.
8. **Deployment hardening:** Add HTTPS/HSTS in production, rotate secrets, protect backups, and use a non-SQLite database.
9. **Accessibility and UX polish:** Add clearer framing guidance, improved retry hints, and spoken/visual feedback for beginners.
10. **Evaluation dashboard:** Produce charts of genuine/impostor distributions and threshold sweeps for quicker interpretation.

By working on these directions, the project can mature from an academic demonstration into a more reliable and thoroughly evaluated biometric authentication prototype.

---

## REFERENCES

[1] J. G. Daugman, “High confidence visual recognition of persons by a test of statistical independence,” *IEEE Transactions on Pattern Analysis and Machine Intelligence*, vol. 15, no. 11, pp. 1148–1161, 1993.

[2] J. G. Daugman, “How iris recognition works,” *IEEE Transactions on Circuits and Systems for Video Technology*, vol. 14, no. 1, pp. 21–30, 2004.

[3] R. P. Wildes, “Iris recognition: An emerging biometric technology,” *Proceedings of the IEEE*, vol. 85, no. 9, pp. 1348–1363, 1997.

[4] W. W. Boles and B. Boashash, “A human identification technique using images of the iris and wavelet transform,” *IEEE Transactions on Signal Processing*, vol. 46, no. 4, pp. 1185–1188, 1998.

[5] L. Ma, T. Tan, Y. Wang, and D. Zhang, “Iris recognition based on multichannel Gabor filtering,” in *Proc. 5th Asian Conference on Computer Vision (ACCV)*, 2002.

[6] A. Jain, S. Pankanti, and S. Prabhakar, “Biometric recognition: Security and privacy concerns,” *IEEE Security & Privacy*, vol. 1, no. 2, pp. 33–42, 2003.

[7] OpenCV Zoo, “Face detection YuNet” and “Face recognition SFace,” MIT License, 2021–2023. [Online]. Available: https://github.com/opencv/opencv_zoo

[8] Django Software Foundation, *Django 5.2 Documentation: Authentication, CSRF, File Uploads, and Deployment*, 2026. [Online]. Available: https://docs.djangoproject.com/

[9] OWASP Foundation, *OWASP Authentication Cheat Sheet* and *OWASP Web Security Testing Guide*, 2025. [Online]. Available: https://owasp.org/

[10] ISO/IEC 19795-1:2021, *Information technology — Biometric performance testing and reporting — Part 1: Principles and framework*, International Organization for Standardization, 2021.
