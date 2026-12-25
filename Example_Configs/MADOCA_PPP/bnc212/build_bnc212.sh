#!/bin/sh
# Build BNC 2.12.18 with Qt 5 (it was written for Qt 4.8).
# usage: ./build_bnc212.sh WORKDIR BNC213_TREE
#   BNC213_TREE: a BNC 2.13 source tree that holds qwt/ and qwtpolar/
#   (the qwt 6.0 shipped with 2.12.18 does not build with Qt 5)
set -e
here=$(cd "$(dirname "$0")" && pwd)
work=$1; new=$2
[ -n "$work" ] && [ -d "$new/qwt" ] || { echo "usage: $0 WORKDIR BNC213_TREE" >&2; exit 1; }
mkdir -p "$work"; cd "$work"
[ -d bnc-2.12.18-source ] || git clone --depth 1 https://github.com/easynavtech/bnc-2.12.18-source
cd bnc-2.12.18-source/BNC_2.12.18
rm -rf qwt qwtpolar && cp -r "$new/qwt" "$new/qwtpolar" .
patch -p2 -N < "$here/bnc-2.12.18-qt5.patch"
H=$(qmake -qt=5 -query QT_INSTALL_HEADERS)
sed -i "s#@QT_HEADERS@#$H#g" src/src.pri
qmake -qt=5 bnc.pro && make -j"$(nproc)"
./bnc --version
