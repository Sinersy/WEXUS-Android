package app.wexus.mobile;
import java.io.*;
import java.security.MessageDigest;
public final class FileDigest {
    private FileDigest(){}
    public static final class Result {
        public final String hex; public final long size,durationMs;
        Result(String h,long n,long d){hex=h;size=n;durationMs=d;}
    }
    public static Result compute(InputStream input) throws Exception {
        if(input==null)throw new IOException("Файл недоступен");
        long start=System.nanoTime(),size=0; MessageDigest md=MessageDigest.getInstance("SHA-256");
        try(InputStream in=input){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1){if(n==0)continue;md.update(b,0,n);size+=n;}}
        StringBuilder out=new StringBuilder(64);for(byte b:md.digest())out.append(Character.forDigit((b&255)>>>4,16)).append(Character.forDigit(b&15,16));
        return new Result(out.toString(),size,(System.nanoTime()-start)/1000000);
    }
}
