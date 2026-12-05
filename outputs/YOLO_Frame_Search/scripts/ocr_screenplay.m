#import <Foundation/Foundation.h>
#import <PDFKit/PDFKit.h>
#import <Vision/Vision.h>
#import <AppKit/AppKit.h>

int main(int argc, const char *argv[]) {
  @autoreleasepool {
    if (argc != 3) return 2;
    NSURL *source = [NSURL fileURLWithPath:@(argv[1])];
    NSString *output = @(argv[2]);
    [[NSFileManager defaultManager] createDirectoryAtPath:output withIntermediateDirectories:YES attributes:nil error:nil];
    PDFDocument *document = [[PDFDocument alloc] initWithURL:source];
    if (!document) return 3;
    NSUInteger total = document.pageCount;
    NSOperationQueue *queue = [NSOperationQueue new]; queue.maxConcurrentOperationCount = 2;
    for (NSUInteger worker = 0; worker < 2; worker++) {
      [queue addOperationWithBlock:^{
        PDFDocument *doc = [[PDFDocument alloc] initWithURL:source];
        for (NSUInteger index = worker; index < total; index += 2) {
          @autoreleasepool {
            NSString *testPage = NSProcessInfo.processInfo.environment[@"OCR_PAGE"];
            if (testPage && index + 1 != testPage.integerValue) continue;
            NSString *file = [output stringByAppendingPathComponent:[NSString stringWithFormat:@"page_%03lu.json", index+1]];
            if ([[NSFileManager defaultManager] fileExistsAtPath:file]) continue;
            PDFPage *page = [doc pageAtIndex:index];
            CGRect bounds = [page boundsForBox:kPDFDisplayBoxMediaBox];
            CGFloat scale = 1800.0 / bounds.size.width;
            size_t width = bounds.size.width * scale, height = bounds.size.height * scale;
            CGColorSpaceRef space = CGColorSpaceCreateDeviceRGB();
            CGContextRef ctx = CGBitmapContextCreate(NULL,width,height,8,width*4,space,kCGImageAlphaPremultipliedLast);
            CGColorSpaceRelease(space);
            if (!ctx) continue;
            CGContextSetRGBFillColor(ctx,1,1,1,1); CGContextFillRect(ctx,CGRectMake(0,0,width,height));
            CGContextScaleCTM(ctx,scale,scale); CGContextTranslateCTM(ctx,-bounds.origin.x,-bounds.origin.y);
            [page drawWithBox:kPDFDisplayBoxMediaBox toContext:ctx];
            CGImageRef image = CGBitmapContextCreateImage(ctx);
            VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
            request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
            request.recognitionLanguages = @[@"en-US"]; request.usesLanguageCorrection = NO;
            VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:image options:@{}];
            NSError *error = nil;
            BOOL ok = [handler performRequests:@[request] error:&error];
            if (ok) {
              NSMutableArray *lines = [NSMutableArray new];
              for (VNRecognizedTextObservation *observation in request.results) {
                VNRecognizedText *text = [observation topCandidates:1].firstObject;
                CGRect b = observation.boundingBox;
                if (text) [lines addObject:@{@"text":text.string,@"confidence":@(text.confidence),@"x":@(b.origin.x),@"y":@(b.origin.y),@"width":@(b.size.width),@"height":@(b.size.height)}];
              }
              // Vision can omit long typewritten lines. Two overlapping column crops
              // recover those lines; retain the full-page reading when it is complete.
              NSMutableArray *fragments = [NSMutableArray new];
              for (NSUInteger col = 0; col < 2; col++) {
                CGFloat left = col ? floor(width * .45) : 0;
                CGFloat cropWidth = col ? width - left : ceil(width * .55);
                CGImageRef crop = CGImageCreateWithImageInRect(image,CGRectMake(left,0,cropWidth,height));
                VNRecognizeTextRequest *part = [VNRecognizeTextRequest new];
                part.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
                part.recognitionLanguages = @[@"en-US"]; part.usesLanguageCorrection = NO;
                VNImageRequestHandler *h = [[VNImageRequestHandler alloc] initWithCGImage:crop options:@{}];
                if ([h performRequests:@[part] error:nil]) for (VNRecognizedTextObservation *ob in part.results) {
                  VNRecognizedText *t = [ob topCandidates:1].firstObject;
                  CGRect b = ob.boundingBox; CGFloat x = (left+b.origin.x*cropWidth)/width;
                  if (t && x < .87) [fragments addObject:@{@"text":t.string,@"confidence":@(t.confidence),@"x":@(x),@"y":@(b.origin.y),@"width":@(b.size.width*cropWidth/width),@"height":@(b.size.height)}];
                }
                CGImageRelease(crop);
              }
              [fragments sortUsingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) { return [b[@"y"] compare:a[@"y"]]; }];
              NSMutableArray *groups = [NSMutableArray new];
              for (NSDictionary *f in fragments) {
                NSMutableArray *group = groups.lastObject;
                NSDictionary *first = group.firstObject;
                if (!first || fabs([first[@"y"] doubleValue]+[first[@"height"] doubleValue]/2-[f[@"y"] doubleValue]-[f[@"height"] doubleValue]/2) > .005) {
                  group=[NSMutableArray new]; [groups addObject:group];
                }
                [group addObject:f];
              }
              for (NSMutableArray *group in groups) {
                [group sortUsingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) { return [a[@"x"] compare:b[@"x"]]; }];
                NSDictionary *first=group.firstObject, *last=group.lastObject;
                NSMutableDictionary *joined=[first mutableCopy]; NSString *text=first[@"text"];
                if (group.count > 1) {
                  NSString *right=last[@"text"]; NSUInteger overlap=0;
                  for (NSUInteger n=1;n<=MIN(text.length,right.length);n++) if ([[text substringFromIndex:text.length-n] caseInsensitiveCompare:[right substringToIndex:n]]==NSOrderedSame) overlap=n;
                  if ([last[@"x"] doubleValue] < [first[@"x"] doubleValue]+[first[@"width"] doubleValue] && overlap==0) continue;
                  text=[text stringByAppendingString:overlap ? [right substringFromIndex:overlap] : [@" " stringByAppendingString:right]];
                  joined[@"width"]=@([last[@"x"] doubleValue]+[last[@"width"] doubleValue]-[first[@"x"] doubleValue]);
                }
                joined[@"text"]=text;
                NSInteger match=-1;
                for (NSUInteger j=0;j<lines.count;j++) {
                  NSDictionary *original=lines[j];
                  if (fabs([original[@"y"] doubleValue]+[original[@"height"] doubleValue]/2-[first[@"y"] doubleValue]-[first[@"height"] doubleValue]/2)<.005) {match=j;break;}
                }
                if (match<0) [lines addObject:joined];
                else if (text.length > [lines[match][@"text"] length]+5) lines[match]=joined;
              }
              [lines sortUsingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) { return [b[@"y"] compare:a[@"y"]]; }];
              NSDictionary *result = @{@"page":@(index+1),@"width":@(width),@"height":@(height),@"engine":@"Apple Vision accurate en-US",@"lines":lines};
              NSData *data = [NSJSONSerialization dataWithJSONObject:result options:NSJSONWritingPrettyPrinted|NSJSONWritingSortedKeys error:&error];
              [data writeToFile:file options:NSDataWritingAtomic error:&error];
              // Source page preview lets users check OCR against the scan directly.
              NSBitmapImageRep *rep = [[NSBitmapImageRep alloc] initWithCGImage:image];
              [[rep representationUsingType:NSBitmapImageFileTypeJPEG properties:@{NSImageCompressionFactor:@0.65}] writeToFile:[file stringByReplacingOccurrencesOfString:@".json" withString:@".jpg"] atomically:YES];
              printf("OCR %lu/%lu: %lu lines\n",index+1,total,lines.count); fflush(stdout);
            } else { fprintf(stderr,"ERROR page %lu: %s\n",index+1,error.description.UTF8String); }
            CGImageRelease(image); CGContextRelease(ctx);
          }
        }
      }];
    }
    [queue waitUntilAllOperationsAreFinished];
  }
  return 0;
}
