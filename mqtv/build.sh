#!/bin/sh
# 重编麻雀引擎包（不需要 javac，用 ecj + d8）
# 依赖：ecj-3.33.0.jar、r8-8.3.37.jar 放在当前目录
set -e
rm -rf out dex && mkdir -p out dex
java -jar ecj.jar -1.8 -nowarn -encoding UTF-8 -d out $(find stub src -name "*.java")
java -cp r8.jar com.android.tools.r8.D8 --min-api 21 --classpath out --output dex \
  out/com/github/catvod/spider/Mqtv.class "out/com/github/catvod/spider/Mqtv\$MiniJson.class"
(cd dex && zip -q ../mq.jar classes.dex)
md5sum mq.jar
