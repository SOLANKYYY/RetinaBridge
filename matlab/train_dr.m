function train_dr(dataRoot,epochs)
% dataRoot = ...\data\raw\aptos2019 ; requires actual train_images and train.csv.
% Uses legacy SeriesNetwork API for compatibility with classify / gradCAM.
if nargin<2, epochs=12; end
root=fileparts(fileparts(mfilename('fullpath'))); rng(42);
splitPath=fullfile(dataRoot,'splits.csv');
assert(isfile(splitPath),'Run python prepare_splits.py on this dataset before training.');
splitHash=file_sha256(splitPath);
assert(strcmp(splitHash,strtrim(fileread(fullfile(dataRoot,'splits.sha256')))),'Split checksum mismatch.');
opts=detectImportOptions(splitPath);
opts=setvartype(opts,{'id_code','filename','sha256','split'},'string');
T=readtable(splitPath,opts);
assert(numel(unique(T.id_code))==height(T),'Duplicate image IDs.');
assert(all(ismember(T.diagnosis,0:4)),'Grades must be integers 0..4.');
assert(all(ismember(T.split,["train","validation","test","external"])),'Unknown partition.');
files=resolve_images(dataRoot,T.id_code);
for i=1:numel(files)
    [~,name,extension]=fileparts(files{i});
    assert(strcmp([name extension],T.filename(i)),'Image name changed since split creation.');
    assert(strcmp(file_sha256(files{i}),T.sha256(i)),'Image checksum mismatch at row %d.',i);
end
Y=categorical(T.diagnosis,0:4,{'0','1','2','3','4'});
ds=imageDatastore(files); ds.Labels=Y; ds.ReadFcn=@readImage;
tr=subset(ds,find(T.split=="train"));
va=subset(ds,find(T.split=="validation"));
te=subset(ds,find(T.split=="test"));
assert(all(countcats(tr.Labels)>0) && all(countcats(va.Labels)>0) && all(countcats(te.Labels)>0),'Each split needs all five classes.');
base=resnet18; lg=layerGraph(base);
lg=replaceLayer(lg,'fc1000',fullyConnectedLayer(5,'Name','dr_fc','WeightLearnRateFactor',10,'BiasLearnRateFactor',10));
classes=categorical({'0','1','2','3','4'}); counts=countcats(tr.Labels); weights=sum(counts)./(5*counts);
lg=replaceLayer(lg,'ClassificationLayer_predictions',classificationLayer('Name','dr_output','Classes',classes,'ClassWeights',weights'));
aug=imageDataAugmenter('RandXReflection',true,'RandRotation',[-15 15]);
train=augmentedImageDatastore([224 224],tr,'DataAugmentation',aug);
opts=trainingOptions('adam','InitialLearnRate',1e-4,'MiniBatchSize',16,'MaxEpochs',epochs,'Shuffle','every-epoch','ValidationData',va, ...
    'ValidationPatience',4,'OutputNetwork','best-validation','GradientThreshold',1, ...
    'LearnRateSchedule','piecewise','LearnRateDropPeriod',5,'LearnRateDropFactor',0.3,'Verbose',true,'Plots','training-progress');
net=trainNetwork(train,lg,opts);
trainFiles=tr.Files; valFiles=va.Files; testFiles=te.Files; testLabels=te.Labels;
if ~isfolder(fullfile(root,'models')), mkdir(fullfile(root,'models')); end
save(fullfile(root,'models','dr_model.mat'),'net','trainFiles','valFiles','testFiles','testLabels','splitHash','-v7.3');
fprintf('Model saved. Run evaluate_dr. Do not tune on the held-out test set.\n');
end
function J=readImage(f)
[J,~]=preprocess_fundus(imread(f));
end
