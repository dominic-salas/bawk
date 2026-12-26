# The speech engine's native code reads these classes and their fields by name.
-keep class com.k2fsa.sherpa.onnx.** { *; }
# Optional formats of the archive library that the app does not use.
-dontwarn org.apache.commons.compress.**
-dontwarn org.tukaani.xz.**
-dontwarn com.github.luben.zstd.**
-dontwarn org.brotli.dec.**
-dontwarn org.objectweb.asm.**
