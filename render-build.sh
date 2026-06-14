#!/usr/bin/env bash
set -o errexit

# تثبيت مكتبات البايثون
pip install -r requirements.txt

# تحميل وتثبيت متصفح Google Chrome مستقر داخل سيرفر ريندر مجاناً
echo "... جاري تحميل وتثبيت متصفح الكروم الحقيقي لتخطي الحماية ..."
STORAGE_DIR=/opt/render/project/.render
mkdir -p $STORAGE_DIR/chrome
cd $STORAGE_DIR/chrome
wget -q https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
dpkg -x google-chrome-stable_current_amd64.deb .