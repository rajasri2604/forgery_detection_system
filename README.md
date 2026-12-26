# forgery_detection_system
# 🔐 Forgery Detection in Academic Certificates Using Hybrid Deep Learning Framework

## 📌 Project Overview

The **Forgery Detection in Academic Certificates Using Hybrid Deep Learning Framework** is an intelligent certificate verification system designed to identify genuine, forged, modified, and suspicious academic certificates.

The system combines OCR (Optical Character Recognition), cryptographic hash comparison, image similarity analysis, and deep learning techniques to improve certificate authentication.

It supports multiple certificate formats, including PDF, JPG, JPEG, and PNG, and provides secure verification through role-based access control, audit logs, and email notifications.

## 🎯 Problem Statement

Traditional academic certificate verification relies heavily on manual inspection, which is time-consuming, expensive, and prone to human errors.

Existing systems often struggle to identify:
- Modified certificate details and altered text.
- Fake signatures and duplicated institutional stamps.
- Duplicate certificates and image manipulations.
- Forgery patterns that have not been previously identified.
- Certificates uploaded in different formats and image qualities.

Our project addresses these challenges through automated and intelligent certificate verification.

## ✨ Key Features

- **User Authentication:** Secure registration and login with password hashing.
- **Role-Based Access:** Separate access for Admin, Staff, and Students.
- **Certificate Upload:** Supports PDF, JPG, JPEG, and PNG formats.
- **Hash-Based Verification:** Uses SHA-256, normalized hashing, and Difference Hash (dHash).
- **OCR Extraction:** Extracts certificate information using Tesseract OCR.
- **Forgery Detection:** Identifies suspicious modifications through hash and similarity analysis.
- **Signature & Stamp Verification:** Siamese Neural Network-based similarity verification approach.
- **Duplicate Detection:** Identifies duplicate and similar certificate uploads.
- **Student Dashboard:** Allows students to manage and self-verify their certificates.
- **Admin Dashboard:** Manages certificates, users, verification activities, and system monitoring.
- **Audit Logs:** Tracks login, upload, verification, and failed activities.
- **Email Notifications:** Sends verification updates and suspicious activity alerts.

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python 3.10+ |
| Backend | Flask |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| OCR | Tesseract OCR, Pytesseract |
| Image Processing | Pillow, PyMuPDF, pdf2image |
| Deep Learning | PyTorch, Torchvision |
| Security | Flask Sessions, Password Hashing |
| Notifications | SMTP / Gmail SMTP |
| Development Tools | VS Code / PyCharm |

## 🧩 Project Modules

### 1. User & Access Control Module
- User registration and login.
- Secure password management.
- Session management.
- Role-based authentication.
- Protected routes and input validation.

### 2. Certificate Management Module
- Upload and manage academic certificates.
- Capture student details such as name, register number, and email.
- Generate and store certificate fingerprints.
- SQLite database integration.
- Student certificate dashboard.
- Certificate self-verification.

### 3. Verification & Fraud Detection Module
- Verify certificates against stored records.
- Exact hash matching.
- Normalized image similarity analysis.
- Duplicate certificate detection.
- Suspicious certificate identification.
- Verification status generation.

### 4. Monitoring, Alerts & Administration Module
- Admin and Staff dashboards.
- Certificate upload and verification management.
- Audit logging and activity tracking.
- Email notifications.
- Suspicious activity alerts.
- System monitoring.

## ⚙️ Working Methodology

1. **Certificate Upload:** Users upload academic certificates in supported formats.
2. **Preprocessing:** Uploaded files are processed for verification.
3. **Hash Generation:** SHA-256, normalized hash, and dHash are generated.
4. **OCR Extraction:** Certificate details are extracted using Tesseract OCR.
5. **Database Validation:** Extracted information is compared with trusted database records.
6. **Similarity Analysis:** Hash and image similarity techniques identify modifications and duplicates.
7. **Signature Verification:** Siamese Network-based similarity checking supports signature and stamp verification.
8. **Result Generation:** The system generates verification results.
9. **Alerts & Logging:** Verification activities are recorded, and email alerts are generated when required.

## 📊 Verification Results

The system provides the following verification outcomes:

| Status | Description |
|---|---|
| Genuine | Certificate matches trusted stored records. |
| Suspicious | Certificate contains mismatches or unusual patterns. |
| Forged | Certificate is identified as manipulated or fraudulent. |
| Not Found | No matching certificate is available in the database. |

## 💻 Hardware Requirements

- Intel i3 / AMD Ryzen 3 processor or higher.
- Minimum 4 GB RAM (8 GB recommended).
- Minimum 2 GB free storage.
- Display resolution: 1366 × 768 or higher.
- Internet connection for email notifications and package installation.

## 🚀 Installation & Setup

### Prerequisites

- Python 3.10 or higher.
- pip package manager.
- Tesseract OCR.
- Git.
- VS Code or PyCharm.

### Step 1: Clone the Repository

```bash
git clone https://github.com/your-username/your-repository-name.git
```

### Step 2: Navigate to the Project Folder

```bash
cd your-repository-name
```

### Step 3: Create a Virtual Environment

```bash
python -m venv venv
```

Activate the environment:

**Windows:**
```bash
venv\Scripts\activate
```

**Linux / macOS:**
```bash
source venv/bin/activate
```

### Step 4: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 5: Configure Tesseract OCR

Install Tesseract OCR and configure its executable path in your Python application if it is not automatically detected.

For PDF image conversion, install the required Poppler dependency as well.

### Step 6: Configure Email Notifications

Configure your SMTP email credentials using environment variables. Avoid uploading passwords, secret keys, or email credentials to GitHub.

### Step 7: Run the Application

```bash
python app.py
```

Open your browser and navigate to:

```text
http://127.0.0.1:5000/
```

*Note: Adjust the startup command according to your actual Flask application entry-point filename.*

## 🧪 Test Cases

| Test Case | Expected Result |
|---|---|
| Valid Certificate | Genuine status |
| Forged Certificate | Suspicious / Forged status |
| Incomplete Certificate | Warning or Suspicious status |
| Duplicate Certificate | Duplicate upload blocked |
| Student Self-Verification | Genuine or No Match result |

## 🔒 Security Features

- Password hashing.
- Role-based access control.
- Secure file handling.
- Protected application routes.
- Audit logs.
- Suspicious activity monitoring.
- Email-based security alerts.

## 🔮 Future Enhancements

- Improve deep learning-based forgery detection.
- Enhance signature and institutional seal verification.
- Integrate advanced anomaly detection techniques.
- Support additional certificate formats.
- Introduce cloud-based certificate storage.
- Improve verification scalability for large institutional databases.

## 👩‍💻 Team Members

1. R. K. Rajasri
2. N. Raji
3. K. J. Reshmaa
4. K. Shahana

**Project Guide:** Dr. D. Suresh

## 📚 Research & Academic Work

**Project Title:** Forgery Detection in Academic Certificates Using Hybrid Deep Learning Framework

**Target Conference**: IEEE International Conference on Mobile Computing and Sustainable Informatics (ICMCSI 2026).

⭐ Conclusion

This project provides an intelligent, secure, and efficient approach to academic certificate verification. By combining OCR, hash-based comparison, image similarity analysis, and deep learning techniques, it helps identify certificate manipulation, detect duplicates, and reduce manual verification efforts.

The system aims to improve trust, accuracy, security, and transparency in academic certificate authentication.

---
