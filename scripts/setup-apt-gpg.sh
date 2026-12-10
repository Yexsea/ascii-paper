#!/usr/bin/env bash
# Generate a dedicated GPG key for signing your GitHub Pages APT repository.
set -euo pipefail

if ! command -v gpg >/dev/null 2>&1; then
    echo "gpg not found. Install it first: sudo apt install gnupg"
    exit 1
fi

read -r -p "Ad / Kullanici adi (ornek: Yexsea): " GPG_NAME
read -r -p "E-posta (GitHub e-postan): " GPG_EMAIL

GPG_NAME="${GPG_NAME:-Yexsea}"
GPG_EMAIL="${GPG_EMAIL:-yexsea@users.noreply.github.com}"

echo ""
echo "Parolasiz (GitHub Actions icin otomatik) RSA 4096 GPG anahtari olusturuluyor..."
gpg --batch --gen-key <<EOF
%no-protection
Key-Type: RSA
Key-Length: 4096
Name-Real: ${GPG_NAME} (ascii-paper APT)
Name-Email: ${GPG_EMAIL}
Expire-Date: 0
%commit
EOF

KEY_ID="$(gpg --list-secret-keys --with-colons "${GPG_EMAIL}" | awk -F: '/^sec/ {print $5; exit}')"
OUT_FILE="/tmp/ascii-paper-gpg-secret.b64"
gpg --armor --export-secret-keys "$KEY_ID" | base64 -w 0 > "$OUT_FILE"
chmod 600 "$OUT_FILE"

echo ""
echo "================================================================="
echo "GPG anahtari olusturuldu! Key ID: ${KEY_ID}"
echo "Base64 gizli anahtar su dosyaya yazildi: ${OUT_FILE}"
echo ""
echo "Simdi GitHub reponda su 2 adimi yap:"
echo "  1. Settings -> Secrets and variables -> Actions -> New repository secret"
echo "     Name : GPG_PRIVATE_KEY"
echo "     Value: $(cat "$OUT_FILE" | head -c 40)... (tum icerigi kopyala: cat ${OUT_FILE})"
echo "  2. Settings -> Pages -> Source: 'GitHub Actions' sec"
echo ""
echo "Secret'i ekledikten sonra guvenlik icin gecici dosyayi sil:"
echo "  rm -f ${OUT_FILE}"
echo "================================================================="
