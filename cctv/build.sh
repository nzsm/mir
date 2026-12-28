#!/bin/bash
set -e
cd "$(dirname "$0")"
rm -rf out dex *.jar
mkdir -p out dex
java -jar /tmp/jt/ecj.jar -1.8 -nowarn -encoding UTF-8 -d out $(find stub src -name "*.java")
java -jar /tmp/jt/ecj.jar -1.8 -nowarn -encoding UTF-8 -cp out -d out Test.java
java -cp /tmp/jt/r8.jar com.android.tools.r8.D8 --min-api 21 --classpath out --output dex \
  out/com/github/catvod/spider/Cctv.class "out/com/github/catvod/spider/Cctv\$MiniJson.class"
(cd dex && zip -q ../cctv.jar classes.dex)
echo "jar: $(stat -c%s cctv.jar) B  md5: $(md5sum cctv.jar | cut -d' ' -f1)"
