import app.wexus.mobile.FileDigest;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
public class FileDigestTest {
 static void verify(byte[] bytes,String expected) throws Exception {
  FileDigest.Result r=FileDigest.compute(new ByteArrayInputStream(bytes));
  if(!r.hex.equals(expected)||r.size!=bytes.length)throw new AssertionError(r.hex);
 }
 public static void main(String[] args)throws Exception {
  verify(new byte[0],"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  verify("abc".getBytes(StandardCharsets.UTF_8),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  byte[] b=new byte[1048579];new java.util.Random(1).nextBytes(b);
  verify(b,HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b)));
  String a=FileDigest.compute(new ByteArrayInputStream(b)).hex;b[70000]^=1;
  if(a.equals(FileDigest.compute(new ByteArrayInputStream(b)).hex))throw new AssertionError("modified byte not detected");
  try{FileDigest.compute(null);throw new AssertionError("null stream accepted");}catch(IOException expected){}
  System.out.println("PASS: Java FileDigest empty, abc, multiblock, changed byte, missing stream");
 }
}
