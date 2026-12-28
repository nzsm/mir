#!/bin/sh
# 重编企鹅体育引擎包（ecj + d8，不需要 javac）
set -e
rm -rf out dex && mkdir -p out dex
java -jar /tmp/jt/ecj.jar -1.8 -nowarn -encoding UTF-8 -d out $(find stub src -name "*.java")
java -cp /tmp/jt/r8.jar com.android.tools.r8.D8 --min-api 21 --classpath out --output dex \
  out/com/github/catvod/spider/Qie.class "out/com/github/catvod/spider/Qie\$MiniJson.class"
(cd dex && zip -q ../qie.jar classes.dex)
md5sum qie.jar
